import type { Metadata } from "next";
import { notFound } from "next/navigation";

import { dropDeadLinks, fillPage } from "@/lib/epc";
import { fetchEpcActivities, fetchEpcOpportunities, fetchEpcPage, fetchEpcPages, fetchEpcPrograms, fetchEpcSite, fetchEpcStories } from "@/lib/epc-server";
import { SITES } from "@/lib/sites";

import { EpcPageView } from "./EpcSections";

const translations = { vi: "/quyen-loi/quoc-te", en: "/en/membership", "zh-Hans": "/zh/member" };
const publicActivities: Record<string, { kinds: string[]; href: string }> = {
  "/dao-tao": { kinds: ["orientation", "course"], href: "/thanh-vien/dao-tao" },
  "/bao-cao-thi-truong": { kinds: ["report"], href: "/thanh-vien/bao-cao" },
  "/phien-hop/quoc-te": { kinds: ["international"], href: "/thanh-vien/phien-quoc-te" },
  "/doan-khao-sat": { kinds: ["tour"], href: "/thanh-vien/doan-khao-sat" },
};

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
    alternates: { canonical: path, languages: Object.values(translations).includes(path) ? translations : undefined },
    openGraph: { type: "website", locale: path === translations.en ? "en_US" : path === translations["zh-Hans"] ? "zh_CN" : "vi_VN",
      siteName: "EPC", url: path, title, description, images: [{ url: SITES.epc.logo, alt: "EPC" }] },
  };
}

export async function EpcRoute({ path }: { path: string }) {
  const d = await load(path);
  if (!d) notFound();
  const up = path.slice(0, path.lastIndexOf("/"));
  const parent = up ? d.pages.find((p) => p.path === up) : null;
  const isNews = path === "/tin-tuc" || up === "/tin-tuc";
  const programKind = new Map([["/mua-chung", "bulk"], ["/combo", "combo"], ["/von-xanh", "green"]]).get(path);
  const news = isNews ? d.pages.filter((p) => p.path.startsWith("/tin-tuc/") && p.path !== path)
    .sort((a, b) => (b.updated_at ?? "").localeCompare(a.updated_at ?? "")) : [];
  const activity = publicActivities[path];
  const lang = path.startsWith("/en/") ? "en" : path.startsWith("/zh/") ? "zh-Hans" : undefined;
  const content = <EpcPageView page={d.page} site={d.site} logo={SITES.epc.logo} parent={parent && { label: fillPage(parent.title, d.site.content), href: parent.path }} />;
  return <>
    {lang ? <div lang={lang}>{content}</div> : content}
    {path === "/cau-chuyen-hoi-vien" ? <Stories /> : null}
    {path === "/co-hoi" ? <Opportunities /> : null}
    {programKind ? <Programs kind={programKind} /> : null}
    {activity ? <Activities {...activity} /> : null}
    {isNews && (news.length || path === "/tin-tuc") ? <section className="ep-sec"><div className="container">
      {up === "/tin-tuc" ? <h2 className="h-display h2 ep-h2">Bài viết khác</h2> : null}
      {news.length ? <ul className="ep-cards">{news.slice(0, up === "/tin-tuc" ? 3 : news.length).map((p) => (
        <li className="ep-card ep-link-card" key={p.path}>
          {p.updated_at ? <span className="ep-sub">{new Date(p.updated_at).toLocaleDateString("vi-VN", { timeZone: "Asia/Ho_Chi_Minh" })}</span> : null}
          <h3><a href={p.path}>{p.title}</a></h3>
        </li>
      ))}</ul> : <p className="ep-note">Tin hoạt động sẽ được cập nhật tại đây.</p>}
    </div></section> : null}
  </>;
}

async function Opportunities() {
  const items = await fetchEpcOpportunities();
  const labels = { buy: "Nhu cầu mua", sell: "Nhu cầu bán", cooperate: "Nhu cầu hợp tác" };
  return <section className="ep-sec"><div className="container">
    {items.length ? <ul className="ep-cards">{items.map((item, i) => <li key={i} className="ep-card">
      <span className="ep-tag">{labels[item.kind]}</span><p>{item.summary}</p>
    </li>)}</ul> : <p className="ep-note">Chưa có nhu cầu được phép công bố.</p>}
    <div className="ep-btn"><a className="btn btn-outline" href="/dang-nhap?next=%2Fthanh-vien%2Fphu-hop">Đăng nhập để xem gợi ý ghép cặp</a></div>
  </div></section>;
}

async function Activities({ kinds, href }: { kinds: string[]; href: string }) {
  const items = (await Promise.all(kinds.map(fetchEpcActivities))).flat();
  return <section className="ep-sec"><div className="container">
    {items.length ? <ul className="ep-cards">{items.map((p) => <li key={p.id} className="ep-card">
      {p.starts_at ? <span className="ep-tag">{new Date(p.starts_at).toLocaleString("vi-VN", { timeZone: "Asia/Ho_Chi_Minh", dateStyle: "short", timeStyle: "short" })}</span> : null}
      <h3>{p.title}</h3><p>{p.summary}</p>
      {p.venue ? <p className="ep-sub">{p.venue}</p> : null}
      <a className="btn btn-outline ep-card-btn" href={`/dang-nhap?next=${encodeURIComponent(href)}`}>Xem trên cổng hội viên</a>
    </li>)}</ul> : <p className="ep-note">Ban thư ký sẽ công bố nội dung tại đây.</p>}
  </div></section>;
}

async function Programs({ kind }: { kind: string }) {
  const programs = await fetchEpcPrograms(kind);
  return <section className="ep-sec"><div className="container">
    {programs.length ? <ul className="ep-cards">{programs.map((p) => <li key={p.id} className="ep-card">
      <span className="ep-tag">Hạn đăng ký {p.closes_on.split("-").reverse().join("/")}</span>
      <h3>{p.title}</h3><p>{p.summary}</p>{p.industry ? <p className="ep-sub">{p.industry}</p> : null}
      <a className="btn btn-primary ep-card-btn" href={`/dang-nhap?next=${encodeURIComponent(`/thanh-vien/mua-chung/${p.id}`)}`}>Đăng nhập để tham gia</a>
    </li>)}</ul> : <p className="ep-note">Chưa có chương trình đang nhận đăng ký.</p>}
  </div></section>;
}

async function Stories() {
  const items = await fetchEpcStories();
  const kinds = { revenue: "Doanh thu mới", savings: "Chi phí tiết kiệm", capital: "Vốn và ưu đãi" };
  return <section className="ep-sec"><div className="container">
    {items.length ? <ul className="ep-cards">{items.map((item) => <li key={item.id} className="ep-card">
      <span className="ep-tag">{kinds[item.kind]}</span><p style={{ whiteSpace: "pre-wrap" }}>{item.story}</p>
    </li>)}</ul> : <p className="ep-note">Chưa có câu chuyện được công bố.</p>}
  </div></section>;
}
