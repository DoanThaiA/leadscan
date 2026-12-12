import type { ReactNode } from "react";

import { RichText } from "@/components/careers/RichText";
import { EventCardItem } from "@/components/events/EventCardItem";
import { EventSections } from "@/components/events/EventSections";
import { type EpcItem, type EpcLink, type EpcPage, type EpcSection, type EpcSite, epcSlug } from "@/lib/epc";
import { fetchEvents } from "@/lib/events-server";

import { ApplyForm, LookupForm } from "./EpcForms";
import { SeatSearch } from "./SeatSearch";

const Arrow = () => <svg className="icon" aria-hidden="true"><use href="#i-arrow" /></svg>;

function articleId(title: string) {
  const number = title.match(/^Điều\s+(\d+)\b/i)?.[1];
  return number ? `dieu-${number}` : undefined;
}

function Head({ s, charter }: { s: EpcSection; charter?: boolean }) {
  if (!s.title && !s.text) return null;
  return (
    <div className="ep-head">
      {s.title ? <h2 className="h-display h2">{s.title}</h2> : null}
      {s.text ? <RichText text={s.text} headingId={charter ? articleId : undefined} /> : null}
    </div>
  );
}

/** Thẻ của 1 mục: có link thì cả tiêu đề bấm được */
function Card({ it, children }: { it: EpcItem; children?: ReactNode }) {
  return (
    <li className="ep-card">
      {it.label ? <span className="ep-tag">{it.label}</span> : null}
      {it.title ? <h3>{it.title}</h3> : null}
      {children}
      {it.text ? <RichText text={it.text} /> : null}
      {it.href ? <a className="ep-more" href={it.href} aria-label={`Xem chi tiết: ${it.title}`}>Xem chi tiết <Arrow /></a> : null}
    </li>
  );
}

async function UpcomingEvents() {
  const events = await fetchEvents();
  const items = (events ?? []).filter((e) => e.phase !== "past").slice(0, 4);
  if (!items.length)
    return <p className="ep-note">{events === null ? "Chưa tải được lịch sự kiện. Vui lòng tải lại trang sau ít phút." : "Lịch sắp tới sẽ được đăng tại đây."}</p>;
  return <div className="cr-grid">{items.map((e) => <EventCardItem key={e.slug} event={e} />)}</div>;
}

function Contact({ site }: { site: EpcSite }) {
  const c = site.content;
  const rows = [
    c.phone && ["Điện thoại", <a key="p" href={`tel:${c.phone.replace(/[^\d+]/g, "")}`}>{c.phone}</a>],
    c.email && ["Email", <a key="e" href={`mailto:${c.email}`}>{c.email}</a>],
    c.address && ["Địa chỉ", c.address],
  ].filter(Boolean) as [string, ReactNode][];
  if (!rows.length) return <p className="ep-note">Thông tin liên hệ đang được cập nhật.</p>;
  return <dl className="ep-contact">{rows.map(([k, v]) => <div key={k}><dt>{k}</dt><dd>{v}</dd></div>)}</dl>;
}

function Body({ s, site }: { s: EpcSection; site: EpcSite }) {
  const { content, chapters, seats } = site;
  switch (s.kind) {
    case "cards":
      return s.items.length ? <ul className="ep-cards">{s.items.map((it, i) => <Card key={i} it={it} />)}</ul> : null;
    case "stats":
      return (
        <dl className="ep-stats">
          {s.items.map((it, i) => <div key={i}><dt>{it.title}</dt><dd>{it.text}</dd></div>)}
        </dl>
      );
    case "steps":
      return (
        <ol className="cr-steps">
          {s.items.map((it, i) => (
            <li key={i}><span className="cr-step-n">BƯỚC {i + 1}</span><h3>{it.title}</h3><p>{it.text}</p></li>
          ))}
        </ol>
      );
    case "faq":
      return (
        <div className="faq ep-faq">
          {s.items.map((it, i) => (
            <details key={i}>
              <summary>{it.title}<svg className="icon" aria-hidden="true"><use href="#i-plus" /></svg></summary>
              <RichText text={it.text} />
            </details>
          ))}
        </div>
      );
    case "fees":
      return (
        <>
          <ul className="ep-fees">
            {s.items.map((it, i) => (
              <Card key={i} it={{ ...it, label: "" }}>{it.label ? <p className="ep-price">{it.label}</p> : null}</Card>
            ))}
          </ul>
          {content.fee_note ? <p className="ep-note">{content.fee_note}</p> : null}
        </>
      );
    case "seats":
      return <SeatSearch chapters={chapters} seats={seats} />;
    case "chapters":
      return chapters.length ? (
        <ul className="ep-cards">
          {chapters.map((c) => {
            const own = seats.filter((x) => x.chapter_id === c.id);
            return (
              <li key={c.id} className="ep-card">
                <h3><a href={`/chi-hoi/${epcSlug(c.name, c.id)}`}>{c.name}</a></h3>
                {c.demo ? <p className="ep-sub">Dữ liệu demo</p> : null}
                {c.area ? <p><b>Địa bàn:</b> {c.area}</p> : null}
                {c.schedule ? <p><b>Lịch họp:</b> {c.schedule}</p> : null}
                {c.description ? <RichText text={c.description} /> : null}
                {own.length ? <p className="ep-sub">{own.filter((x) => x.status === "open").length}/{own.length} ghế còn trống</p> : null}
              </li>
            );
          })}
        </ul>
      ) : <p className="ep-note">Danh sách Chi hội đang được cập nhật.</p>;
    case "events":
      return <UpcomingEvents />;
    case "contact":
      return <Contact site={site} />;
    case "guest_form":
    case "member_form":
      return <ApplyForm kind={s.kind === "guest_form" ? "guest" : "member"} chapters={chapters.filter((c) => !c.demo)} seats={seats.filter((s) => !s.demo)}
        guestEvents={site.guest_events} consentText={content.consent_text} />;
    case "lookup_form":
      return <LookupForm />;
    default:
      return null;
  }
}

async function Section({ s, site, charter }: { s: EpcSection; site: EpcSite; charter?: boolean }) {
  if (s.kind === "event_list") return <EventSections events={await fetchEvents()} emptyNote={s.text || "Sự kiện mới sẽ được đăng tại đây."} />;
  const button = s.button && s.href ? (
    <a href={s.href} className={s.kind === "cta" ? "btn btn-primary" : "btn btn-outline"}>{s.button}</a>
  ) : null;
  // eslint-disable-next-line @next/next/no-img-element
  const image = s.image ? <img className="ep-img" src={s.image} alt="" loading="lazy" /> : null;
  if (s.kind === "cta")
    return (
      <section className="ep-sec">
        <div className="container"><div className="ep-cta"><Head s={s} />{button}</div></div>
      </section>
    );
  return (
    <section className={`ep-sec ep-k-${s.kind}${charter ? " ep-charter" : ""}`}>
      <div className="container">
        {image && s.kind === "text" ? <div className="ep-split"><Head s={s} charter={charter} />{image}</div> : <><Head s={s} charter={charter} />{image}</>}
        <Body s={s} site={site} />
        {button ? <div className="ep-btn">{button}</div> : null}
      </div>
    </section>
  );
}

function Buttons({ items: all }: { items: EpcLink[] }) {
  const items = all.filter((b) => b.href);
  if (!items.length) return null;
  return (
    <div className="cr-cta">
      {items.map((b, i) => <a key={i} href={b.href} className={i ? "btn btn-outline" : "btn btn-primary"}>{b.label}</a>)}
    </div>
  );
}

/** Dựng 1 trang từ nội dung CMS. parent = trang cấp trên (đường dẫn dẫn hướng). */
export function EpcPageView({ page, site, logo, parent }: { page: EpcPage; site: EpcSite; logo: string; parent?: EpcLink | null }) {
  const home = page.path === "/";
  const charter = page.path === "/gioi-thieu/dieu-le";
  const articles = charter ? page.sections.flatMap((s) => s.text.split("\n")
    .filter((line) => line.startsWith("## Điều "))
    .map((line) => line.slice(3))) : [];
  const showFeeNote = ["/quyen-loi/nha-may", "/quyen-loi/doi-tac-giai-phap", "/quyen-loi/sang-lap", "/quyen-loi/quoc-te"].includes(page.path);
  const hero = (
    <div>
      <h1 className="h-display">{page.title}</h1>
      {page.lead ? <p className="cr-lead">{page.lead}</p> : null}
      {showFeeNote && site.content.fee_note ? <p className="ep-note">{site.content.fee_note}</p> : null}
      {charter ? <a className="btn btn-outline ep-charter-download" href="/dieu-le/dieu-le-hoi-vien-epc-v1-2026-12-11.pdf"
        download>Tải dự thảo v1.0 (PDF)</a> : null}
      <Buttons items={page.buttons} />
    </div>
  );
  return (
    <>
      <section className={home ? "pt-hero" : "ep-hero"}>
        <div className="container">
          {home ? (
            <div className="pt-hero-grid">
              {hero}
              {/* eslint-disable-next-line @next/next/no-img-element */}
              <div className="ep-hero-logo"><img src={logo} alt="" /></div>
            </div>
          ) : (
            <>
              <nav className="cr-crumb" aria-label="Đường dẫn">
                <a href="/">Trang chủ</a><span aria-hidden="true">/</span>
                {parent ? <><a href={parent.href}>{parent.label}</a><span aria-hidden="true">/</span></> : null}
                <span aria-current="page">{page.title}</span>
              </nav>
              {hero}
            </>
          )}
        </div>
      </section>
      {articles.length ? (
        <nav className="ep-toc container" aria-label="Mục lục điều lệ">
          <details>
            <summary>Mục lục {articles.length} điều</summary>
            <ol>{articles.map((title) => <li key={title}><a href={`#${articleId(title)}`}>{title}</a></li>)}</ol>
          </details>
        </nav>
      ) : null}
      {page.sections.map((s, i) => <Section key={i} s={s} site={site} charter={charter} />)}
    </>
  );
}
