import type { Metadata } from "next";
import { notFound } from "next/navigation";

import { dropDeadLinks, fillPage } from "@/lib/epc";
import { fetchEpcPage, fetchEpcPages, fetchEpcSite, fetchEpcStories } from "@/lib/epc-server";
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
  const isNews = path === "/tin-tuc" || up === "/tin-tuc";
  const news = isNews ? d.pages.filter((p) => p.path.startsWith("/tin-tuc/") && p.path !== path)
    .sort((a, b) => (b.updated_at ?? "").localeCompare(a.updated_at ?? "")) : [];
  return <>
    <EpcPageView page={d.page} site={d.site} logo={SITES.epc.logo} parent={parent && { label: fillPage(parent.title, d.site.content), href: parent.path }} />
    {path === "/cau-chuyen-hoi-vien" ? <Stories /> : null}
    {isNews && (news.length || path === "/tin-tuc") ? <section className="ep-sec"><div className="container">
      {up === "/tin-tuc" ? <h2>Bài viết khác</h2> : null}
      {news.length ? <ul className="ep-cards">{news.slice(0, up === "/tin-tuc" ? 3 : news.length).map((p) => (
        <li className="ep-card" key={p.path}><h3><a href={p.path}>{p.title}</a></h3></li>
      ))}</ul> : <p className="ep-note">Tin hoạt động sẽ được cập nhật tại đây.</p>}
    </div></section> : null}
  </>;
}

async function Stories() {
  const items = await fetchEpcStories();
  const kinds = { revenue: "Doanh thu mới", savings: "Chi phí tiết kiệm", capital: "Vốn và ưu đãi" };
  return <section className="ep-sec"><div className="container">
    {items.length ? <ul className="ep-cards">{items.map((item) => <li key={item.id} className="ep-card">
      <h2>{kinds[item.kind]}</h2><p style={{ whiteSpace: "pre-wrap" }}>{item.story}</p>
    </li>)}</ul> : <p className="ep-note">Chưa có câu chuyện được công bố.</p>}
  </div></section>;
}
