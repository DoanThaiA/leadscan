import type { Metadata } from "next";
import { notFound } from "next/navigation";

import { RichText } from "@/components/careers/RichText";
import { epcSlug, SEAT_STATUS, TIERS } from "@/lib/epc";
import { type EpcPublicMember, fetchEpcDirectory, fetchEpcSite } from "@/lib/epc-server";

const chapterPattern = /^\/chi-hoi\/([a-z0-9]+(?:-[a-z0-9]+)*-(-?\d+))$/;
const memberPattern = /^\/hoi-vien\/([a-z0-9]+(?:-[a-z0-9]+)*-(-?\d+))$/;
const industryPattern = /^\/phan-nganh\/(\d{4})$/;
export const isDirectoryRoute = (path: string) => path === "/hoi-vien" ||
  chapterPattern.test(path) || memberPattern.test(path) || industryPattern.test(path);

export async function epcDirectoryMetadata(path: string): Promise<Metadata> {
  const found = await details(path, {});
  return found ? { title: found.title, alternates: { canonical: path }, robots: found.demo ? { index: false } : undefined } : { robots: { index: false } };
}

function memberList(items: EpcPublicMember[]) {
  if (!items.length) return <p className="ep-note">Chưa có hồ sơ công khai phù hợp.</p>;
  return <ul className="ep-cards ep-fill">{items.map((m) => {
    const href = `/hoi-vien/${epcSlug(m.company, m.id)}`;
    return <li key={m.id} className="ep-card ep-link-card">
      <span className="ep-mono" aria-hidden="true">{m.company.replace(/^(công ty|cty|ctcp|tnhh|cổ phần|\s)+/gi, "").charAt(0).toUpperCase() || "E"}</span>
      <h3><a href={href}>{m.company}</a></h3>
      {m.industry ? <p>{m.industry}</p> : null}
      <p className="ep-meta">{[...new Set(m.chapters.map((c) => c.name))].map((n) => <span key={n}>{n}</span>)}
        {m.demo ? <span className="demo">Dữ liệu demo</span> : null}</p>
    </li>;
  })}</ul>;
}

async function details(path: string, search: Record<string, string | string[] | undefined>) {
  const chapter = path.match(chapterPattern);
  const member = path.match(memberPattern);
  const industry = path.match(industryPattern);
  if (path === "/hoi-vien") {
    const q = typeof search.q === "string" ? search.q.slice(0, 120) : "";
    const cid = typeof search["chi-hoi"] === "string" && /^-?\d+$/.test(search["chi-hoi"]) ? search["chi-hoi"] : "";
    const query = new URLSearchParams(cid ? { q, chapter_id: cid } : { q });
    const [items, site] = await Promise.all([fetchEpcDirectory(`?${query}`), fetchEpcSite()]);
    const demo = site.chapters.some((c) => c.demo);
    return { title: "Danh bạ hội viên", demo, body: <>
      {demo ? <p className="ep-note">Danh bạ đang hiển thị hồ sơ minh họa.</p> : null}
      <form className="ep-filter" role="search">
        <div className="fld"><label htmlFor="dir-q">Doanh nghiệp hoặc ngành</label>
          <input id="dir-q" type="search" name="q" defaultValue={q} maxLength={120} placeholder="Ví dụ: bao bì, cơ khí" /></div>
        <div className="fld"><label htmlFor="dir-ch">Chi hội</label><select id="dir-ch" name="chi-hoi" defaultValue={cid}>
          <option value="">Tất cả</option>{site.chapters.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}
        </select></div>
        <button className="btn btn-primary ep-filter-go"><svg className="icon" aria-hidden="true"><use href="#i-search" /></svg>Tìm</button>
      </form>
      {memberList(items)}
    </> };
  }
  if (member) {
    const [m] = await fetchEpcDirectory(`?account_id=${member[2]}`);
    if (!m || epcSlug(m.company, m.id) !== member[1]) return null;
    return { title: m.company, demo: m.demo, body: <>
      {m.demo ? <p className="ep-note">Hồ sơ doanh nghiệp minh họa.</p> : null}
      <dl className="ep-contact ep-facts">
        {m.industry ? <div><dt>Ngành</dt><dd>{m.industry}</dd></div> : null}
        {m.chapters.map((c) => <div key={`${c.id}-${c.tier}`}><dt>{TIERS[c.tier] ?? "Hội viên"}</dt>
          <dd><a href={`/chi-hoi/${epcSlug(c.name, c.id)}`}>{c.name}</a></dd></div>)}
      </dl>
      {m.introduction ? <div className="ep-prose"><RichText text={m.introduction} /></div> : null}
      {m.demo ? null : <div className="ep-btn"><a className="btn btn-primary" href="/lien-he">Đề nghị kết nối qua ban thư ký</a></div>}
    </> };
  }
  if (chapter) {
    const site = await fetchEpcSite();
    const c = site.chapters.find((row) => String(row.id) === chapter[2]);
    if (!c || epcSlug(c.name, c.id) !== chapter[1]) return null;
    const [items, seats] = await Promise.all([fetchEpcDirectory(`?chapter_id=${c.id}`), site.seats.filter((s) => s.chapter_id === c.id)]);
    return { title: c.name, demo: c.demo, body: <>
      {c.demo ? <p className="ep-note">Chi hội minh họa.</p> : null}
      {c.area || c.schedule || seats.length ? <dl className="ep-contact ep-facts">
        {c.area ? <div><dt>Địa bàn</dt><dd>{c.area}</dd></div> : null}
        {c.schedule ? <div><dt>Lịch sinh hoạt</dt><dd>{c.schedule}</dd></div> : null}
        {seats.length ? <div><dt>Ghế phân ngành</dt><dd><a href="/phan-nganh">
          {seats.filter((s) => s.status === "open").length}/{seats.length} ghế còn trống</a></dd></div> : null}
      </dl> : null}
      {c.description ? <div className="ep-prose"><RichText text={c.description} /></div> : null}
      <h2 className="h-display h2 ep-h2">Hội viên công khai</h2>
      {memberList(items)}
    </> };
  }
  if (industry) {
    const site = await fetchEpcSite();
    const seats = site.seats.filter((s) => s.kind === "factory" && s.vsic === industry[1]);
    if (!seats.length) return null;
    const names = new Map(site.chapters.map((c) => [c.id, c.name]));
    return { title: `Phân ngành VSIC ${industry[1]}`, demo: seats.every((s) => s.demo), body: <ul className="ep-cards">
      {seats.map((s) => <li key={s.id} className="ep-card"><span className={`ep-st ${s.status}`}>{SEAT_STATUS[s.status]}</span><h3>{s.name}</h3>
        <p>{[names.get(s.chapter_id), s.segment].filter(Boolean).join(" · ")}</p>
        {s.demo ? <p className="ep-sub">Dữ liệu demo</p> : s.status !== "held" ? <a className={`btn ${s.status === "open" ? "btn-primary" : "btn-outline"} ep-card-btn`} href={`/gia-nhap/nop-don?ghe=${s.id}`}>{s.status === "open" ? "Nộp đơn ghế này" : "Đăng ký chờ ghế"}</a> : null}
      </li>)}
    </ul> };
  }
  return null;
}

export async function EpcDirectory({ path, search }: { path: string; search: Record<string, string | string[] | undefined> }) {
  const found = await details(path, search);
  if (!found) notFound();
  const crumb = path === "/hoi-vien" ? null : path.startsWith("/hoi-vien/") ? { href: "/hoi-vien", label: "Danh bạ hội viên" }
    : path.startsWith("/chi-hoi/") ? { href: "/chi-hoi", label: "Các Chi hội" } : { href: "/phan-nganh", label: "Tra cứu ghế phân ngành" };
  return <>
    <header className="ep-hero"><div className="container">
      <nav className="cr-crumb" aria-label="Đường dẫn">
        <a href="/">Trang chủ</a><span aria-hidden="true">/</span>
        {crumb ? <><a href={crumb.href}>{crumb.label}</a><span aria-hidden="true">/</span></> : null}
        <span aria-current="page">{found.title}</span>
      </nav>
      <h1 className="h-display">{found.title}</h1>
    </div></header>
    <section className="ep-sec"><div className="container">{found.body}</div></section>
  </>;
}
