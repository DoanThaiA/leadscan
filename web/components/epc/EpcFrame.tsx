import type { ReactNode } from "react";

import type { EpcMenuItem, EpcSettings } from "@/lib/epc";
import { SITES, type SiteBrand } from "@/lib/sites";

// link tới trang đang ẩn đã bị xoá href (dropDeadLinks)
const live = (m: EpcMenuItem) => m.children.filter((c) => c.href);

/** Đầu trang (menu 2 cấp) + chân trang của website EPC. Menu, nút, chân trang sửa ở /admin/noi-dung/cai-dat. */
export function EpcFrame({ site, settings: s, children }: { site: SiteBrand; settings: EpcSettings; children: ReactNode }) {
  return (
    <>
      <a className="ep-skip" href="#main">Tới nội dung chính</a>
      <header className="pt-header ep-header">
        <div className="container pt-header-in">
          <a href="/" className="pt-brand" aria-label="EPC, về trang chủ">
            {/* eslint-disable-next-line @next/next/no-img-element */}
            <img src={site.logo} alt="EPC" className="pt-logo" />
          </a>
          <nav className="ep-nav" aria-label="Menu chính">
            <ul>
              <li><a href="/hoi-vien">Hội viên</a></li>
              {s.menu.filter((m) => m.href || live(m).length).map((m, i) => (
                <li key={i}>
                  <a href={m.href || undefined}>{m.label}</a>
                  {live(m).length ? <ul>{live(m).map((c, j) => <li key={j}><a href={c.href}>{c.label}</a></li>)}</ul> : null}
                </li>
              ))}
            </ul>
          </nav>
          <div className="ep-head-r">
            <a className="ep-login" href="/dang-nhap"><svg className="icon" aria-hidden="true"><use href="#i-user" /></svg>Đăng nhập</a>
            {s.cta.href ? <a href={s.cta.href} className="btn btn-primary pt-cta">{s.cta.label}</a> : null}
            <details className="ep-menu">
              <summary aria-label="Mở menu"><svg className="icon" aria-hidden="true"><use href="#i-menu" /></svg></summary>
              <nav aria-label="Menu trên điện thoại">
                <a href="/dang-nhap">Đăng nhập hội viên</a>
                <a href="/hoi-vien">Danh bạ hội viên</a>
                {s.menu.filter((m) => m.href || live(m).length).map((m, i) => (
                  <div key={i}>
                    {live(m).length ? <b>{m.label}</b> : m.href ? <a href={m.href}>{m.label}</a> : null}
                    {live(m).map((c, j) => <a key={j} href={c.href}>{c.label}</a>)}
                  </div>
                ))}
              </nav>
            </details>
          </div>
        </div>
      </header>
      <main id="main">{children}</main>
      <footer className="pt-footer ep-footer">
        <div className="container ep-footer-in">
          <div className="ep-footer-about">
            {/* eslint-disable-next-line @next/next/no-img-element */}
            <img src={site.mark} alt="" />
            <p>{s.footer_text}</p>
            {s.phone ? <p>Điện thoại: <a href={`tel:${s.phone.replace(/[^\d+]/g, "")}`}>{s.phone}</a></p> : null}
            {s.email ? <p>Email: <a href={`mailto:${s.email}`}>{s.email}</a></p> : null}
            {s.address ? <p>{s.address}</p> : null}
          </div>
          {s.footer.map((col, i) => (
            <nav key={i} aria-label={col.label}>
              <b>{col.label}</b>
              {live(col).map((c, j) => <a key={j} href={c.href}>{c.label}</a>)}
            </nav>
          ))}
        </div>
        <div className="container pt-footer-note">
          © {new Date().getFullYear()} {site.name}. Vận hành trên nền tảng <a href={SITES.leadscan.url} target="_blank" rel="noopener">LeadScan</a>.
        </div>
      </footer>
    </>
  );
}
