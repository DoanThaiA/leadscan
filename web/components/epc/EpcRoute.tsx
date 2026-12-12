import type { Metadata } from "next";
import { notFound } from "next/navigation";

import { dropDeadLinks, fillPage } from "@/lib/epc";
import { fetchEpcPage, fetchEpcPages, fetchEpcSite } from "@/lib/epc-server";
import { SITES } from "@/lib/sites";

import { EpcPageView } from "./EpcSections";

async function load(path: string) {
  const [page, site, pages] = await Promise.all([fetchEpcPage(path), fetchEpcSite(), fetchEpcPages()]);
  return page ? { page: dropDeadLinks(fillPage(page, site.content), new Set(pages.map((p) => p.path))), site, pages } : null;
}

export async function epcMetadata(path: string): Promise<Metadata> {
  const d = await load(path);
  if (!d) return { title: "Không tìm thấy trang", robots: { index: false } };
  const { page } = d;
  const description = page.seo_description || page.lead;
  const title = page.seo_title || page.title;
  return {
    title: page.seo_title ? { absolute: page.seo_title } : page.title,
    description,
    alternates: { canonical: path },
    openGraph: { type: "website", locale: "vi_VN", siteName: "EPC", url: path, title, description, images: [{ url: SITES.epc.logo, alt: "EPC" }] },
  };
}

export async function EpcRoute({ path }: { path: string }) {
  const d = await load(path);
  if (!d) notFound();
  const up = path.slice(0, path.lastIndexOf("/"));
  const parent = up ? d.pages.find((p) => p.path === up) : null;
  return <EpcPageView page={d.page} site={d.site} logo={SITES.epc.logo} parent={parent && { label: fillPage(parent.title, d.site.content), href: parent.path }} />;
}
