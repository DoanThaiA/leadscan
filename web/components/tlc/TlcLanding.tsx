"use client";

import { type FormEvent, useEffect, useRef, useState } from "react";

import { fill, type TlcCardSection, type TlcLabels, type TlcPublicClass } from "@/lib/tlc";

/** Trang ghi danh 1 lớp TLC (thiết kế "Landing page đăng ký lớp AI – TLC"). Mọi chữ lấy từ data.content (CMS). */
export default function TlcLanding({ data }: { data: TlcPublicClass }) {
  const c = data.content;
  const [taken, setTaken] = useState(data.taken);
  const [sent, setSent] = useState(false);
  const cap = Math.max(1, data.capacity);
  const left = Math.max(0, cap - taken);
  const full = left === 0 && !sent;
  const closed = !data.is_open && !sent;
  const L = c.labels;
  const seats = fill(L.seats_text, { left, cap, taken });
  const canEnroll = !sent && !closed && !full;

  // Điện thoại: đã cuộn qua form mà chưa tới dải kêu gọi cuối trang → hiện thanh "Ghi danh" dính đáy màn hình
  const panelRef = useRef<HTMLDivElement>(null);
  const ctaRef = useRef<HTMLElement>(null);
  const [barOn, setBarOn] = useState(false);
  useEffect(() => {
    const check = () => {
      const p = panelRef.current?.getBoundingClientRect();
      const cta = ctaRef.current?.getBoundingClientRect();
      if (!p || !cta) return;
      setBarOn(p.bottom < 0 && cta.top > window.innerHeight);
    };
    check();
    window.addEventListener("scroll", check, { passive: true });
    window.addEventListener("resize", check);
    return () => { window.removeEventListener("scroll", check); window.removeEventListener("resize", check); };
  }, []);
  const showBar = canEnroll && barOn;

  return (
    <div className="tlc">
      <header className="tlc-top">
        <div className="tlc-wrap tlc-top-in">
          <div className="tlc-brand">
            {c.partner_logo ? (
              <>
                <img className="tlc-partner" src={c.partner_logo} alt={c.partner_name || "Đối tác"} height={34} />
                <span className="tlc-x" aria-hidden="true">×</span>
              </>
            ) : null}
            <img src="/tlc/leadscan-logo.svg" alt="LeadScan" width={125} height={24} />
          </div>
          {c.program ? <span className="tlc-prog">{c.program}</span> : null}
        </div>
      </header>

      {data.classes?.length > 1 ? (
        <nav className="tlc-switch" aria-label="Chọn lớp">
          <div className="tlc-wrap tlc-switch-in">
            {data.classes.map((k, i) => (
              <a key={k.slug} href={`/${k.slug}`} className={k.slug === data.slug ? "on" : undefined} aria-current={k.slug === data.slug ? "page" : undefined}>
                {L.switch_item ? <small>{fill(L.switch_item, { n: i + 1 })}</small> : null}
                <span>{k.title}</span>
              </a>
            ))}
          </div>
        </nav>
      ) : null}

      <main>
        <section className="tlc-hero">
          <div className="tlc-wrap tlc-hero-in">
            <div className="tlc-hero-main">
              {c.eyebrow ? <div className="tlc-eyebrow">{c.eyebrow}</div> : null}
              <h1>{c.title}</h1>
              {c.intro ? <p className="tlc-intro">{c.intro}</p> : null}
              <dl className="tlc-facts">
                {c.duration ? <div><dt>{L.duration}</dt><dd>{c.duration}</dd></div> : null}
                <div><dt>{L.seats}</dt><dd>{seats}</dd></div>
                {c.schedule ? <div><dt>{L.schedule}</dt><dd>{c.schedule}</dd></div> : null}
                {c.location ? <div><dt>{L.location}</dt><dd>{c.location}</dd></div> : null}
              </dl>
            </div>
            <div className="tlc-panel" id="ghi-danh" ref={panelRef}>
              {sent ? (
                <div className="tlc-done">
                  <svg width="44" height="44" viewBox="0 0 24 24" fill="none" stroke="#004B87" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><circle cx="12" cy="12" r="10" /><path d="M8 12l3 3 5-6" /></svg>
                  <div className="tlc-h">{c.success_title || "Đã ghi danh thành công"}</div>
                  {c.success_text ? <p>{c.success_text}</p> : null}
                  {left > 0 && data.is_open ? <button type="button" className="tlc-btn-dark" onClick={() => setSent(false)}>{L.again}</button> : null}
                </div>
              ) : closed || full ? (
                <div className="tlc-done">
                  <div className="tlc-h">{closed ? L.closed_title : fill(L.full_title, { cap })}</div>
                  {c.full_text ? <p>{c.full_text}</p> : null}
                  <ContactRows L={L} deadline={c.deadline} contact={c.contact} />
                </div>
              ) : (
                <EnrollForm data={data} taken={taken} cap={cap} left={left} onDone={(t) => { setTaken(t); setSent(true); }} onFull={() => setTaken(cap)} />
              )}
            </div>
          </div>
        </section>

        <CardsSection s={c.audience} />

        {c.agenda.items.length ? (
          <section className="tlc-sec alt">
            <div className="tlc-wrap tlc-sec-in">
              <SideHead s={c.agenda} />
              <div className="tlc-sec-body">
                <ol className="tlc-agenda">
                  {c.agenda.items.map((it, i) => it.is_break ? (
                    <li key={i} className="brk"><span>{[it.time, it.duration].filter(Boolean).join(" · ")}</span><span>{it.title}</span></li>
                  ) : (
                    <li key={i}>
                      <div className="when"><div className="tm">{it.time}</div><div className="du">{it.duration}</div></div>
                      <div><div className="tt">{it.title}</div>{it.text ? <div className="tx">{it.text}</div> : null}</div>
                    </li>
                  ))}
                </ol>
              </div>
            </div>
          </section>
        ) : null}

        <CardsSection s={c.outcomes} numbered />
        <CardsSection s={c.faq} alt />

        <section className="tlc-cta" ref={ctaRef}>
          <img className="tlc-pat" src="/tlc/pattern.svg" alt="" aria-hidden="true" />
          <div className="tlc-wrap tlc-cta-in">
            <div>
              <div className="tlc-cta-title">{c.cta_title}</div>
              <div className="tlc-cta-text">{[seats, c.cta_text].filter(Boolean).join(" · ")}</div>
            </div>
            <a className="tlc-btn" href="#ghi-danh">{c.cta_button || "Ghi danh ngay"}</a>
          </div>
        </section>
      </main>

      <div className={showBar ? "tlc-bar-m on" : "tlc-bar-m"} aria-hidden={!showBar}>
        <div>
          <b>{c.title}</b>
          <span>{seats}</span>
        </div>
        <a className="tlc-btn" href="#ghi-danh" tabIndex={showBar ? 0 : -1}>{c.cta_button || "Ghi danh ngay"}</a>
      </div>

      <footer className="tlc-foot">
        <div className="tlc-wrap tlc-foot-in">
          <div className="tlc-foot-brand">
            <img src="/tlc/leadscan-logo.svg" alt="LeadScan" width={104} height={20} />
            {c.footer_text ? <span>{c.footer_text}</span> : null}
          </div>
          {data.others.length ? (
            <div className="tlc-foot-links">
              {data.others.map((o) => <a key={o.slug} href={`/${o.slug}`}>{fill(L.other_class, { title: o.title })}</a>)}
            </div>
          ) : null}
        </div>
      </footer>
    </div>
  );
}

function SideHead({ s }: { s: { label: string; title: string; lead: string } }) {
  return (
    <div className="tlc-sec-head">
      {s.label ? <p className="tlc-label">{s.label}</p> : null}
      <h2>{s.title}</h2>
      {s.lead ? <p className="tlc-lead">{s.lead}</p> : null}
    </div>
  );
}

function CardsSection({ s, alt, numbered }: { s: TlcCardSection; alt?: boolean; numbered?: boolean }) {
  if (!s.items.length && !s.title) return null;
  return (
    <section className={alt ? "tlc-sec alt" : "tlc-sec"}>
      <div className="tlc-wrap tlc-sec-in">
        <SideHead s={s} />
        <div className="tlc-sec-body">
          <div className="tlc-grid">
            {s.items.map((it, i) => (
              <div key={i} className="tlc-card">
                {numbered ? <div className="tlc-num">{i + 1}</div> : null}
                <h3>{it.title}</h3>
                {it.text ? <p>{it.text}</p> : null}
              </div>
            ))}
          </div>
        </div>
      </div>
    </section>
  );
}

function ContactRows({ L, deadline, contact }: { L: TlcLabels; deadline: string; contact: string }) {
  if (!deadline && !contact) return null;
  return (
    <div className="tlc-contact">
      {deadline ? <><span>{L.deadline}</span><b>{deadline}</b></> : null}
      {contact ? <><span>{L.contact}</span><b>{contact}</b></> : null}
    </div>
  );
}

function EnrollForm({
  data, taken, cap, left, onDone, onFull,
}: {
  data: TlcPublicClass;
  taken: number;
  cap: number;
  left: number;
  onDone: (taken: number) => void;
  onFull: () => void;
}) {
  const c = data.content;
  const L = c.labels;
  const started = useRef(Date.now());
  const [name, setName] = useState("");
  const [dept, setDept] = useState("");
  const [hp, setHp] = useState("");
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState("");
  const [fields, setFields] = useState<Record<string, string>>({});

  async function submit(e: FormEvent) {
    e.preventDefault();
    const f: Record<string, string> = {};
    if (name.trim().length < 2) f.full_name = "Vui lòng nhập họ và tên.";
    if (!dept) f.department = "Vui lòng chọn phòng ban.";
    setFields(f);
    setErr("");
    if (Object.keys(f).length) return;
    setBusy(true);
    try {
      const r = await fetch(`/api/tlc/classes/${data.slug}/enroll`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ full_name: name, department: dept, website_url: hp, elapsed_ms: Date.now() - started.current }),
      });
      const d = await r.json().catch(() => ({}));
      if (r.ok && d.ok) {
        setName("");
        setDept("");
        started.current = Date.now();
        onDone(typeof d.taken === "number" ? d.taken : taken + 1);
        return;
      }
      setFields(d.fields ?? {});
      setErr(d.message ?? "Gửi chưa thành công, vui lòng thử lại.");
      if (r.status === 409 && /đủ .* ghế/.test(d.message ?? "")) onFull();
    } catch {
      setErr("Không kết nối được máy chủ. Kiểm tra mạng và thử lại.");
    } finally {
      setBusy(false);
    }
  }

  const pct = Math.round((Math.min(taken, cap) / cap) * 100);
  return (
    <form onSubmit={submit} noValidate className="tlc-form">
      <h2 className="tlc-h">{c.form_title || "Đăng ký ghi danh"}</h2>
      <div className="tlc-seat">
        <div className="tlc-seat-row">
          <div>{L.seats_left.split("{left}").map((part, i) => (i ? <span key={i}><strong>{left}</strong>{fill(part, { cap, taken })}</span> : fill(part, { cap, taken })))}</div>
          <div className="tlc-seat-n">{fill(L.seats_taken, { taken, cap, left })}</div>
        </div>
        <div role="progressbar" aria-label="Số ghế đã ghi danh" aria-valuemin={0} aria-valuemax={cap} aria-valuenow={taken} className="tlc-bar">
          <div style={{ width: `${pct}%` }} />
        </div>
      </div>
      <div className="tlc-hp" aria-hidden="true">
        <label>Website <input tabIndex={-1} autoComplete="off" value={hp} onChange={(e) => setHp(e.target.value)} /></label>
      </div>
      <label className="tlc-fld">
        {L.name}
        <input name="ten" autoComplete="name" placeholder={L.name_placeholder} maxLength={100} value={name} onChange={(e) => setName(e.target.value)} aria-invalid={!!fields.full_name} />
        {fields.full_name ? <span className="tlc-ferr">{fields.full_name}</span> : null}
      </label>
      <label className="tlc-fld">
        {L.department}
        <select name="phongban" value={dept} onChange={(e) => setDept(e.target.value)} aria-invalid={!!fields.department}>
          <option value="">{L.department_placeholder}</option>
          {c.departments.map((d) => <option key={d}>{d}</option>)}
        </select>
        {fields.department ? <span className="tlc-ferr">{fields.department}</span> : null}
      </label>
      {err ? <div className="tlc-alert" role="alert">{err}</div> : null}
      <button className="tlc-btn" type="submit" disabled={busy}>{busy ? L.sending : c.submit_label || "Gửi ghi danh"}</button>
      <ContactRows L={L} deadline={c.deadline} contact={c.contact} />
    </form>
  );
}
