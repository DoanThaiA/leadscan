"use client";

import { type CSSProperties, type RefObject, useCallback, useEffect, useMemo, useRef, useState } from "react";

import { RichText } from "@/components/careers/RichText";
import { fmtRange, type BoardCheckin, type BoardCompany, type BoardGroup, type EventBoard } from "@/lib/events";

/**
 * Dashboard sự kiện công khai: sân khấu 1920×1080 tự co giãn vừa màn hình (máy chiếu, laptop);
 * màn hẹp (điện thoại) chuyển sang bố cục cuộn dọc. Mọi số liệu lấy từ API, gọi lại vài giây 1 lần.
 */

const POLL_MS = 4000;
const PAGE_SIZE = 4;
const ROTATE_MS = 8000;
const WELCOME_MS = 7000;
const WELCOME_FAST_MS = 3500; // nhiều người check-in liền nhau → đổi nhanh hơn để kịp chào hết
const SPOT_MS = 8000; // mỗi công ty trên dải giới thiệu

const ICONS: Record<string, string> = {
  supply: '<path d="M2 20a2 2 0 0 0 2 2h16a2 2 0 0 0 2-2V8l-7 5V8l-7 5V4a2 2 0 0 0-2-2H4a2 2 0 0 0-2 2Z"/><path d="M17 18h1M12 18h1M7 18h1"/>',
  retail: '<path d="M3 9 4.5 3h15L21 9"/><path d="M3 9a3 3 0 0 0 6 0 3 3 0 0 0 6 0 3 3 0 0 0 6 0"/><path d="M5 12v9h14v-9"/><path d="M9 21v-5h6v5"/>',
  intl: '<circle cx="12" cy="12" r="10"/><path d="M2 12h20M12 2a15 15 0 0 1 0 20 15 15 0 0 1 0-20"/>',
  marketing: '<path d="m3 11 18-5v12L3 14v-3z"/><path d="M11.6 16.8a3 3 0 1 1-5.8-1.6"/>',
  b2b: '<rect x="3" y="8" width="18" height="13" rx="1"/><path d="M12 8v13M3 13h18M7.5 8a2.5 2.5 0 1 1 4.5-1.5V8M16.5 8A2.5 2.5 0 1 0 12 6.5V8"/>',
  other: '<path d="M16 21v-2a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v2"/><circle cx="9" cy="7" r="4"/><path d="M22 21v-2a4 4 0 0 0-3-3.87M16 3.13a4 4 0 0 1 0 7.75"/>',
  group: '<rect x="4" y="2" width="16" height="20" rx="2"/><path d="M9 22v-4h6v4M8 6h.01M16 6h.01M12 6h.01M12 10h.01M12 14h.01M16 10h.01M16 14h.01M8 10h.01M8 14h.01"/>',
  userCheck: '<path d="M16 21v-2a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v2"/><circle cx="9" cy="7" r="4"/><path d="m16 11 2 2 4-4"/>',
  clock: '<circle cx="12" cy="12" r="10"/><path d="M12 6v6l4 2"/>',
  check: '<path d="M20 6 9 17l-5-5"/>',
  x: '<path d="M18 6 6 18M6 6l12 12"/>',
  chev: '<path d="m9 18 6-6-6-6"/>',
  max: '<path d="M8 3H5a2 2 0 0 0-2 2v3M21 8V5a2 2 0 0 0-2-2h-3M3 16v3a2 2 0 0 0 2 2h3M16 21h3a2 2 0 0 0 2-2v-3"/>',
  min: '<path d="M8 3v3a2 2 0 0 1-2 2H3M21 8h-3a2 2 0 0 1-2-2V3M3 16h3a2 2 0 0 1 2 2v3M16 21v-3a2 2 0 0 1 2-2h3"/>',
};

function Ico({ n }: { n: string }) {
  return <svg className="i" viewBox="0 0 24 24" aria-hidden="true" dangerouslySetInnerHTML={{ __html: ICONS[n] ?? ICONS.group }} />;
}

const oneLine = (s: string) => s.replace(/\s+/g, " ").trim();
const arrived = (c: BoardCompany) => c.people.some((p) => p.checked_in);
const people = (c: BoardCompany) => c.people.map((p) => p.name + (p.qty > 1 ? ` (+${p.qty - 1})` : "")).join(", ");
const vn = (local: string) => Date.parse(`${local}+07:00`); // giờ lịch trình là giờ Việt Nam, không kèm múi giờ
const checkinKey = (c: BoardCheckin) => `${c.id}:${c.at}`;
// Ảnh chào theo giới tính khách (cột gender của đăng ký); chưa rõ giới tính → không hiện ảnh
const AVATAR: Record<string, string> = { male: "/avatars/khach-nam.svg", female: "/avatars/khach-nu.svg" };

function Avatar({ gender, className }: { gender: string; className: string }) {
  const src = AVATAR[gender];
  // eslint-disable-next-line @next/next/no-img-element
  return src ? <img className={className} src={src} alt="" aria-hidden="true" /> : null;
}

const CLOCK = new Intl.DateTimeFormat("vi-VN", { timeZone: "Asia/Ho_Chi_Minh", hour: "2-digit", minute: "2-digit", second: "2-digit", hourCycle: "h23" });
const DAY = new Intl.DateTimeFormat("vi-VN", { timeZone: "Asia/Ho_Chi_Minh", weekday: "long", day: "2-digit", month: "2-digit", year: "numeric" });
const HM = new Intl.DateTimeFormat("vi-VN", { timeZone: "Asia/Ho_Chi_Minh", hour: "2-digit", minute: "2-digit", hourCycle: "h23" });

function fmtDur(ms: number): string {
  const m = Math.ceil(ms / 60000);
  if (m >= 1440) return `${Math.floor(m / 1440)} ngày ${Math.floor((m % 1440) / 60)} giờ`;
  if (m >= 60) return `${Math.floor(m / 60)} giờ ${m % 60} phút`;
  return `${m} phút`;
}

/** "Business Matching CLB A × B: Chủ đề" → nhãn "Business Matching" + chủ đề to */
function splitTitle(title: string, host: string, partner: string): { kicker: string; main: string } {
  const at = title.indexOf(": ");
  if (at < 0) return { kicker: "", main: title };
  let k = title.slice(0, at);
  for (const x of [host, partner]) if (x) k = k.replace(x, "");
  k = k.replace(/[×&|]|\s-\s/g, " ").replace(/\s+/g, " ").trim();
  return { kicker: k.length <= 28 ? k : "", main: title.slice(at + 2).trim() };
}

// ------------------------------------------------------------------ dữ liệu & thời gian

function useBoard(initial: EventBoard) {
  const [data, setData] = useState(initial);
  const [offline, setOffline] = useState(false);
  const [offset, setOffset] = useState(0); // lệch giữa đồng hồ máy chiếu và máy chủ

  useEffect(() => {
    let stop = false;
    let timer: ReturnType<typeof setTimeout>;
    let tag = "";
    let fails = 0;
    async function poll() {
      try {
        const r = await fetch(`/api/events/${encodeURIComponent(initial.event.slug)}/dashboard`, {
          cache: "no-store",
          headers: tag ? { "If-None-Match": tag } : undefined,
          signal: AbortSignal.timeout(10000),
        });
        if (r.status !== 304 && !r.ok) throw new Error(String(r.status));
        const server = Date.parse(r.headers.get("date") ?? "");
        if (r.ok) {
          const d = (await r.json()) as EventBoard;
          if (stop) return;
          tag = r.headers.get("etag") ?? "";
          setData(d);
        }
        if (stop) return;
        if (server) {
          const diff = server - Date.now();
          setOffset(Math.abs(diff) > 5000 ? diff : 0);
        }
        fails = 0;
        setOffline(false);
      } catch {
        if (++fails >= 3 && !stop) setOffline(true);
      }
      if (!stop) timer = setTimeout(poll, POLL_MS);
    }
    poll();
    return () => {
      stop = true;
      clearTimeout(timer);
    };
  }, [initial.event.slug]);
  return { data, offline, offset };
}

/** Giờ hiện tại; null khi render phía máy chủ để không lệch HTML */
function useNow(offset: number): number | null {
  const [now, setNow] = useState<number | null>(null);
  useEffect(() => {
    const tick = () => setNow(Date.now() + offset);
    tick();
    const t = setInterval(tick, 1000);
    return () => clearInterval(t);
  }, [offset]);
  return now;
}

/** Hàng đợi lời chào: người check-in sau khi màn hình đã mở, lần lượt từng người */
function useWelcome(checkins: BoardCheckin[]): { current: BoardCheckin | null; waiting: number } {
  const seen = useRef<Set<string> | null>(null);
  const [queue, setQueue] = useState<BoardCheckin[]>([]);

  useEffect(() => {
    if (!seen.current) {
      seen.current = new Set(checkins.map(checkinKey)); // mở trang: không chào lại người đã đến trước
      return;
    }
    const known = seen.current;
    const fresh = checkins.filter((c) => !known.has(checkinKey(c)));
    fresh.forEach((c) => known.add(checkinKey(c)));
    const valid = new Set(checkins.map(checkinKey)); // lễ tân bấm nhầm rồi bỏ → gỡ khỏi hàng đợi
    setQueue((q) => [...q.filter((c) => valid.has(checkinKey(c))), ...fresh]);
  }, [checkins]);

  const current = queue[0] ?? null;
  const curKey = current ? checkinKey(current) : "";
  const fast = queue.length > 3;
  useEffect(() => {
    if (!curKey) return;
    const t = setTimeout(() => setQueue((q) => (q[0] && checkinKey(q[0]) === curKey ? q.slice(1) : q)), fast ? WELCOME_FAST_MS : WELCOME_MS);
    return () => clearTimeout(t);
  }, [curKey, fast]);

  return { current, waiting: Math.max(0, queue.length - 1) };
}

// ------------------------------------------------------------------ màn hình

/** Co giãn sân khấu 1920×1080; màn hẹp thì bỏ co giãn, xếp dọc và cuộn */
function useFit(ref: RefObject<HTMLDivElement | null>): boolean {
  const [flow, setFlow] = useState(false);
  useEffect(() => {
    const fit = () => {
      const w = window.innerWidth;
      const h = window.innerHeight;
      const isFlow = w < 1000 || w / h < 1.15;
      setFlow(isFlow);
      const el = ref.current;
      if (!el) return;
      if (isFlow) el.style.transform = "";
      else {
        const s = Math.min(w / 1920, h / 1080);
        el.style.transform = `translate(${(w - 1920 * s) / 2}px,${(h - 1080 * s) / 2}px) scale(${s})`;
      }
    };
    fit();
    window.addEventListener("resize", fit);
    document.addEventListener("fullscreenchange", fit);
    return () => {
      window.removeEventListener("resize", fit);
      document.removeEventListener("fullscreenchange", fit);
    };
  }, [ref]);
  return flow;
}

export default function EventDashboard({ initial }: { initial: EventBoard }) {
  const { data, offline, offset } = useBoard(initial);
  const now = useNow(offset);
  const welcome = useWelcome(data.checkins);
  const stage = useRef<HTMLDivElement>(null);
  const flow = useFit(stage);
  const [open, setOpen] = useState<{ group: string; company: number } | null>(null);

  const byGroup = useMemo(() => {
    const m: Record<string, BoardCompany[]> = {};
    for (const c of data.companies) (m[c.group] ??= []).push(c);
    return m;
  }, [data.companies]);
  const groupOf = useMemo(() => Object.fromEntries(data.groups.map((g) => [g.key, g])), [data.groups]);
  const openGroup = open ? groupOf[open.group] : undefined;
  const n = data.groups.length;
  const cols = n > 4 ? 3 : n > 1 ? 2 : 1;
  const show = useCallback((group: string, company = 0) => setOpen({ group, company }), []);
  const e = data.event;

  return (
    <div className={flow ? "evd flow" : "evd"}>
      <div className="stage" ref={stage}>
        <svg className="bg" viewBox="0 0 1920 1080" preserveAspectRatio="none" aria-hidden="true">
          <defs>
            <linearGradient id="evd-gg" x1="0" x2="1">
              <stop offset="0" stopColor="#D4AF37" stopOpacity="0" />
              <stop offset=".5" stopColor="#F5DE9B" stopOpacity=".85" />
              <stop offset="1" stopColor="#D4AF37" stopOpacity="0" />
            </linearGradient>
          </defs>
          <g fill="none" stroke="url(#evd-gg)">
            <path d="M-40 230 C 380 -60, 820 -70, 1060 30" strokeWidth="3" />
            <path d="M-40 250 C 400 -30, 800 -40, 1040 50" strokeWidth="1.2" opacity=".6" />
            <path d="M1100 1130 C 1500 960, 1780 820, 1980 640" strokeWidth="3" />
            <path d="M1120 1140 C 1520 980, 1790 850, 1980 670" strokeWidth="1.2" opacity=".6" />
          </g>
        </svg>

        <Head data={data} now={now} />
        <Spotlight companies={data.companies} groups={groupOf} flow={flow} onOpen={show} />

        <main>
          <section className="cards" aria-label="Các nhóm kết nối" style={{ "--cols": cols, "--rows": Math.ceil(n / cols) } as CSSProperties}>
            {data.groups.map((g) => <Card key={g.key} g={g} list={byGroup[g.key] ?? []} onOpen={show} />)}
          </section>
          <aside>
            <Welcome {...welcome} data={data} groups={groupOf} />
            <Timeline data={data} now={now} />
          </aside>
        </main>

        <footer>
          {e.venue || e.address ? <span><b>Địa điểm:</b> {[e.venue, e.address].filter(Boolean).join(" – ")}</span> : null}
          {e.host ? <span className="sep"><b>Chủ trì:</b> {e.host}</span> : null}
          {e.partner ? <span className="sep"><b>Chủ nhà:</b> {e.partner}</span> : null}
        </footer>
        <FullscreenButton />
        {offline ? <div className="toast" role="status">Mất kết nối, đang thử lại…</div> : null}
        {open && openGroup ? <GroupModal key={open.group} g={openGroup} list={byGroup[open.group] ?? []} first={open.company} onClose={() => setOpen(null)} /> : null}
      </div>
    </div>
  );
}

function Head({ data, now }: { data: EventBoard; now: number | null }) {
  const e = data.event;
  const t = splitTitle(e.title, e.host, e.partner);
  const pct = data.participants ? Math.min(100, (data.checked_in / data.participants) * 100) : 0;
  const size = t.main.length <= 30 ? 42 : t.main.length <= 44 ? 32 : 25;
  return (
    <header>
      <div className="hc hc1">
        <div className="brand">
          {e.host ? <span>{e.host}</span> : null}
          {e.host && e.partner ? <span className="x">×</span> : null}
          {e.partner ? <span>{e.partner}</span> : null}
          {t.kicker ? <span className="bm">{t.kicker}</span> : null}
        </div>
        <h1 className="ev-title" style={{ "--fs": `${size}px` } as CSSProperties}>{t.main}</h1>
        <div className="ev-date"><Ico n="clock" /><b>{fmtRange(e.starts_at, e.ends_at)}</b></div>
      </div>
      <div className="hc">
        <div className="lab"><Ico n="other" />Số người tham gia</div>
        <div className="big" data-testid="participants">{data.participants}</div>
        <div className="sub"><b>{data.companies.length}</b> doanh nghiệp, đơn vị</div>
      </div>
      <div className="hc">
        <div className="lab"><Ico n="userCheck" />Đã check-in</div>
        <div className="big" data-testid="checked-in" key={data.checked_in}>{data.checked_in}</div>
        <div className="bar"><i style={{ width: `${pct}%` }} /></div>
        <div className="sub"><b>{Math.round(pct)}%</b> đã có mặt</div>
      </div>
      <div className="hc hc4">
        <div className="clock">{now === null ? "--:--:--" : CLOCK.format(now)}</div>
        <div className="sub">{now === null ? " " : DAY.format(now)}</div>
      </div>
    </header>
  );
}

/** Dải giới thiệu: mỗi lần 1 công ty với đủ thông tin, 8 giây thì chuyển. Rê chuột thì dừng, bấm vào mở nhóm của công ty đó */
function Spotlight({ companies, groups, flow, onOpen }: { companies: BoardCompany[]; groups: Record<string, BoardGroup>; flow: boolean; onOpen: (g: string, c: number) => void }) {
  const [idx, setIdx] = useState(0);
  const [paused, setPaused] = useState(false);
  const box = useRef<HTMLSpanElement>(null);
  const text = useRef<HTMLSpanElement>(null);
  const n = companies.length;
  const i = n ? idx % n : 0;
  const c = companies[i];
  const needs = c ? oneLine(c.needs) : "";

  useEffect(() => {
    if (paused || n < 2) return;
    const t = setTimeout(() => setIdx((i + 1) % n), SPOT_MS);
    return () => clearTimeout(t);
  }, [i, n, paused]);

  // Nhu cầu luôn hiện đủ: co cỡ chữ cho vừa khung; vẫn dài hơn khung thì chữ tự cuộn hết trong lượt của công ty đó
  useEffect(() => {
    const b = box.current;
    const t = text.current;
    if (!b || !t) return;
    let size = flow ? 16 : 26;
    const min = 14;
    t.style.fontSize = `${size}px`;
    while (size > min && t.offsetHeight > b.clientHeight) t.style.fontSize = `${--size}px`;
    const over = t.offsetHeight - b.clientHeight;
    if (over <= 2) return;
    const a = t.animate(
      [{ transform: "none" }, { transform: "none", offset: 0.15 }, { transform: `translateY(${-over}px)`, offset: 0.9 }, { transform: `translateY(${-over}px)` }],
      { duration: SPOT_MS, fill: "forwards" },
    );
    return () => a.cancel();
  }, [c?.id, needs, flow]);

  if (!c) return <section className="spot"><p className="sp-empty">Danh sách doanh nghiệp sẽ hiện tại đây khi có đăng ký.</p></section>;
  const g = groups[c.group];
  const who = people(c);
  return (
    <section className="spot" aria-label="Giới thiệu doanh nghiệp tham gia" onMouseEnter={() => setPaused(true)} onMouseLeave={() => setPaused(false)}>
      <button type="button" className={arrived(c) ? "sp in" : "sp"} key={c.id} onClick={() => onOpen(c.group, c.id)}>
        <span className="ico"><Ico n={g?.kind || "group"} /></span>
        <span className="sp-id">
          <b className={c.name.length > 60 ? "sm" : undefined}>{c.name}</b>
          {who !== c.name ? <span className="sp-who">{who}</span> : null}
          <span className="sp-meta">
            <em>{g?.name}</em>
            {g?.contact ? <span>Đầu mối: {g.contact}</span> : null}
            {arrived(c) ? <span className="ok"><Ico n="check" />Đã có mặt</span> : null}
          </span>
        </span>
        <span className="sp-need">
          <small>Nhu cầu kết nối</small>
          <span className="sp-box" ref={box}><span className="sp-text" ref={text}>{needs || "Chưa cập nhật nhu cầu"}</span></span>
        </span>
      </button>
      {n > 1 ? <><span className="sp-count">{i + 1}/{n}</span><span className="sp-bar" key={`${c.id}-${paused}`}><i className={paused ? "off" : undefined} style={{ animationDuration: `${SPOT_MS}ms` }} /></span></> : null}
    </section>
  );
}

function Card({ g, list, onOpen }: { g: BoardGroup; list: BoardCompany[]; onOpen: (g: string, c?: number) => void }) {
  const pages = Math.max(1, Math.ceil(list.length / PAGE_SIZE));
  const [tick, setTick] = useState(0);
  useEffect(() => {
    if (pages < 2) return;
    const t = setInterval(() => setTick((x) => x + 1), ROTATE_MS);
    return () => clearInterval(t);
  }, [pages]);
  const p = tick % pages;
  return (
    <div className="card" onClick={() => onOpen(g.key)}>
      <button type="button" className="ch" aria-label={`Xem nhóm ${g.name}`} onClick={(ev) => { ev.stopPropagation(); onOpen(g.key); }}>
        <span className="ico"><Ico n={g.kind || "group"} /></span>
        <span className="ch-tx">
          <span className="h2">{g.name}</span>
          {g.contact ? <small>Đầu mối: <b>{g.contact}</b></small> : null}
        </span>
        <span className="cnt" title="Số đơn vị trong nhóm">{list.length}</span>
      </button>
      <div className="cb">
        {list.slice(p * PAGE_SIZE, p * PAGE_SIZE + PAGE_SIZE).map((c) => (
          <button type="button" className="row" key={`${p}-${c.id}`} onClick={(ev) => { ev.stopPropagation(); onOpen(g.key, c.id); }}>
            <span className={arrived(c) ? "dot in" : "dot"}>{arrived(c) ? <Ico n="check" /> : null}</span>
            <span className="t">
              <span className="nm">{c.name}</span>
              <span className="need">{oneLine(c.needs) || "Chưa cập nhật nhu cầu"}</span>
            </span>
          </button>
        ))}
        {!list.length ? <p className="none">Chưa có đơn vị đăng ký</p> : null}
        {pages > 1 ? <div className="pager" aria-hidden="true">{Array.from({ length: pages }, (_, i) => <i key={i} className={i === p ? "on" : undefined} />)}</div> : null}
      </div>
    </div>
  );
}

function Welcome({ current, waiting, data, groups }: { current: BoardCheckin | null; waiting: number; data: EventBoard; groups: Record<string, BoardGroup> }) {
  const recent = data.checkins.slice(-3).reverse();
  if (current) {
    const g = groups[current.group];
    return (
      <section className="welcome hot" aria-live="polite">
        <div className={AVATAR[current.gender] ? "w-in has-av" : "w-in"} key={checkinKey(current)}>
          <Avatar gender={current.gender} className="w-av" />
          <div className="w-txt">
            <div className="w-lab">Chào mừng</div>
            <div className={current.name.length > 22 ? "w-name sm" : "w-name"}>{current.name}</div>
            {current.company ? <div className="w-co">{current.company}</div> : null}
            <div className="w-meta">
              <span className="ok"><Ico n="check" />Check-in thành công</span>
              {current.qty > 1 ? <span>Đoàn {current.qty} người</span> : null}
              {g ? <span>{g.name}</span> : null}
            </div>
            {waiting ? <div className="w-wait">và {waiting} khách vừa đến</div> : null}
          </div>
        </div>
      </section>
    );
  }
  return (
    <section className="welcome" aria-live="polite">
      <div className="w-lab">Chào mừng quý khách</div>
      {recent.length ? (
        <>
          <ul className="w-list">
            {recent.map((c) => (
              <li key={checkinKey(c)}>
                {AVATAR[c.gender] ? <Avatar gender={c.gender} className="w-av-sm" /> : <Ico n="check" />}
                <span><b>{c.name}</b>{c.company ? <small>{c.company}</small> : null}</span>
                {c.at ? <time>{HM.format(Date.parse(c.at))}</time> : null}
              </li>
            ))}
          </ul>
        </>
      ) : (
        <p className="w-hint">Vui lòng đưa mã QR trong email cho lễ tân để check-in.</p>
      )}
    </section>
  );
}

function Timeline({ data, now }: { data: EventBoard; now: number | null }) {
  const items = data.agenda;
  if (!items.length) return <section className="tl"><h3>Timeline chương trình</h3><p className="none">Chương trình đang cập nhật</p></section>;
  const start = vn(items[0].start);
  const end = Math.max(...items.map((i) => vn(i.end)));
  const phase = now === null ? "" : now < start ? "before" : now >= end ? "after" : "live";
  const txt = now === null ? " " : phase === "before" ? `Còn ${fmtDur(start - now)}` : phase === "after" ? "Đã kết thúc" : "Đang diễn ra";
  return (
    <section className="tl">
      <div className="tl-h"><h3>Timeline chương trình</h3><span className={`phase ${phase}`}>{txt}</span></div>
      <ol>
        {items.map((it) => {
          const s = vn(it.start);
          const f = vn(it.end);
          const cls = now === null ? "" : now >= f ? "done" : now >= s ? "now" : "";
          return (
            <li key={it.start + it.title} className={cls} title={it.desc ? `${it.title}: ${it.desc}` : it.title}>
              <span className="mk">{cls === "done" ? <Ico n="check" /> : null}</span>
              <time>{it.start.slice(11, 16)}</time>
              <span className="tt">{it.title}{cls === "now" && now !== null ? <small>đến {it.end.slice(11, 16)} · còn {fmtDur(f - now)}</small> : null}</span>
            </li>
          );
        })}
      </ol>
    </section>
  );
}

function GroupModal({ g, list, first, onClose }: { g: BoardGroup; list: BoardCompany[]; first: number; onClose: () => void }) {
  const [openIds, setOpenIds] = useState<Set<number>>(() => new Set(first ? [first] : []));
  const closeRef = useRef<HTMLButtonElement>(null);
  const bodyRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    closeRef.current?.focus();
    bodyRef.current?.querySelector(".mr.open")?.scrollIntoView({ block: "start" });
    const key = (ev: KeyboardEvent) => { if (ev.key === "Escape") onClose(); };
    window.addEventListener("keydown", key);
    return () => window.removeEventListener("keydown", key);
    // eslint-disable-next-line react-hooks/exhaustive-deps -- chỉ chạy lúc mở
  }, []);

  const toggle = (id: number) => setOpenIds((s) => {
    const n = new Set(s);
    if (!n.delete(id)) n.add(id);
    return n;
  });

  return (
    <div className="modal" onClick={(ev) => { if (ev.target === ev.currentTarget) onClose(); }}>
      <div className="mb" role="dialog" aria-modal="true" aria-label={g.name}>
        <div className="mh">
          <span className="ico"><Ico n={g.kind || "group"} /></span>
          <h2>{g.name}{g.contact ? <small>Đầu mối: <b>{g.contact}</b></small> : null}</h2>
          <span className="cnt">{list.length}</span>
          <button type="button" className="x" onClick={onClose} ref={closeRef} aria-label="Đóng"><Ico n="x" /></button>
        </div>
        <div className="ml" ref={bodyRef}>
          {g.desc ? <RichText text={g.desc} className="g-desc" /> : null}
          <h3>{list.length ? `${list.length} đơn vị trong nhóm` : "Chưa có đơn vị đăng ký trong nhóm này"}</h3>
          {list.map((c) => {
            const on = openIds.has(c.id);
            return (
              <div key={c.id} className={on ? "mr open" : "mr"}>
                <button type="button" className="top" aria-expanded={on} onClick={() => toggle(c.id)}>
                  <span className="nm">{c.name}</span>
                  {arrived(c) ? <span className="ok"><Ico n="check" />Đã có mặt</span> : null}
                  <span className="chev"><Ico n="chev" /></span>
                </button>
                {on ? (
                  <div className="full">
                    <div className="meta">{c.people.map((p, i) => <span key={i} className={p.checked_in ? "chip in" : "chip"}>{p.checked_in ? <Ico n="check" /> : null}{p.name}{p.qty > 1 ? ` · ${p.qty} người` : ""}</span>)}</div>
                    {c.needs || "Chưa cập nhật nhu cầu"}
                  </div>
                ) : <p className="peek">{oneLine(c.needs)}</p>}
              </div>
            );
          })}
        </div>
      </div>
    </div>
  );
}

function FullscreenButton() {
  const [on, setOn] = useState(false);
  const [blocked, setBlocked] = useState(false);
  useEffect(() => {
    const f = () => setOn(!!document.fullscreenElement);
    document.addEventListener("fullscreenchange", f);
    return () => document.removeEventListener("fullscreenchange", f);
  }, []);
  async function toggle() {
    try {
      if (document.fullscreenElement) await document.exitFullscreen();
      else await document.documentElement.requestFullscreen();
    } catch {
      setBlocked(true);
      setTimeout(() => setBlocked(false), 3500);
    }
  }
  return (
    <>
      <button type="button" className="fs" onClick={toggle}><Ico n={on ? "min" : "max"} />{on ? "Thoát toàn màn hình" : "Toàn màn hình"}</button>
      {blocked ? <div className="toast" role="status">Trình duyệt đang chặn toàn màn hình. Hãy nhấn F11.</div> : null}
    </>
  );
}
