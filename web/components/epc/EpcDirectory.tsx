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
  return <ul className="ep-cards">{items.map((m) => <li key={m.id} className="ep-card">
    <h3><a href={`/hoi-vien/${epcSlug(m.company, m.id)}`}>{m.company}</a></h3>
    {m.industry ? <p>{m.industry}</p> : null}
    {m.demo ? <p className="ep-sub">Dữ liệu demo</p> : null}
    <p>{[...new Set(m.chapters.map((c) => c.name))].join(", ")}</p>
  </li>)}</ul>;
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
      <form className="ep-filter">
        <label className="fld">Doanh nghiệp hoặc ngành<input name="q" defaultValue={q} maxLength={120} /></label>
        <label className="fld">Chi hội<select name="chi-hoi" defaultValue={cid}>
          <option value="">Tất cả</option>{site.chapters.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}
        </select></label>
        <button className="btn btn-outline">Tìm</button>
      </form>
      {memberList(items)}
    </> };
  }
  if (member) {
    const [m] = await fetchEpcDirectory(`?account_id=${member[2]}`);
    if (!m || epcSlug(m.company, m.id) !== member[1]) return null;
    return { title: m.company, demo: m.demo, body: <>
      {m.demo ? <p className="ep-note">Hồ sơ doanh nghiệp minh họa.</p> : null}
      {m.industry ? <p>{m.industry}</p> : null}
      {m.introduction ? <RichText text={m.introduction} /> : null}
      <ul>{m.chapters.map((c) => <li key={`${c.id}-${c.tier}`}><a href={`/chi-hoi/${epcSlug(c.name, c.id)}`}>{c.name}</a>
        {TIERS[c.tier] ? ` · ${TIERS[c.tier]}` : ""}</li>)}</ul>
      {m.demo ? null : <a className="btn btn-outline" href="/lien-he">Đề nghị kết nối qua ban thư ký</a>}
    </> };
  }
  if (chapter) {
    const site = await fetchEpcSite();
    const c = site.chapters.find((row) => String(row.id) === chapter[2]);
    if (!c || epcSlug(c.name, c.id) !== chapter[1]) return null;
    const [items, seats] = await Promise.all([fetchEpcDirectory(`?chapter_id=${c.id}`), site.seats.filter((s) => s.chapter_id === c.id)]);
    return { title: c.name, demo: c.demo, body: <>
      {c.demo ? <p className="ep-note">Chi hội minh họa.</p> : null}
      {c.area ? <p>Địa bàn {c.area}</p> : null}
      {c.schedule ? <p>Lịch sinh hoạt {c.schedule}</p> : null}
      {c.description ? <RichText text={c.description} /> : null}
      {seats.length ? <p><a href="/phan-nganh">{seats.filter((s) => s.status === "open").length} ghế còn trống</a></p> : null}
      <h2>Hội viên công khai</h2>
      {memberList(items)}
    </> };
  }
  if (industry) {
    const site = await fetchEpcSite();
    const seats = site.seats.filter((s) => s.kind === "factory" && s.vsic === industry[1]);
    if (!seats.length) return null;
    const names = new Map(site.chapters.map((c) => [c.id, c.name]));
    return { title: `Phân ngành VSIC ${industry[1]}`, demo: seats.every((s) => s.demo), body: <ul className="ep-cards">
      {seats.map((s) => <li key={s.id} className="ep-card"><h3>{s.name}</h3>
        <p>{[names.get(s.chapter_id), s.segment].filter(Boolean).join(", ")}</p><p>{SEAT_STATUS[s.status]}</p>
        {s.demo ? <p className="ep-sub">Dữ liệu demo</p> : s.status !== "held" ? <a className="btn btn-outline" href={`/gia-nhap/nop-don?ghe=${s.id}`}>{s.status === "open" ? "Nộp đơn ghế này" : "Đăng ký chờ ghế"}</a> : null}
      </li>)}
    </ul> };
  }
  return null;
}

export async function EpcDirectory({ path, search }: { path: string; search: Record<string, string | string[] | undefined> }) {
  const found = await details(path, search);
  if (!found) notFound();
  return <>
    <header className="ep-hero"><div className="container"><h1 className="h-display">{found.title}</h1></div></header>
    <section className="ep-sec"><div className="container">{found.body}</div></section>
  </>;
}
