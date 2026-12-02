"use client";

import { useCallback, useEffect, useRef, useState } from "react";

import { articleHref } from "@/lib/blog";
import type { ProgramImage, TrainingProgram } from "@/lib/training";
import { TRAINING_SECTION } from "@/lib/training";

const DWELL = 5000; // tự chuyển chương trình sau mỗi 5 giây (dừng khi rê chuột / chạm / focus / mở ảnh lớn)

const fmtDate = (d: string) => new Intl.DateTimeFormat("vi-VN", { day: "2-digit", month: "2-digit", year: "numeric" }).format(new Date(`${d}T00:00:00`));

function Dots() {
  return (
    <svg width="20" height="20" viewBox="0 0 48 48" aria-hidden="true">
      <g fill="#004B87"><circle cx="8" cy="8" r="4" /><circle cx="24" cy="8" r="5" /><circle cx="40" cy="8" r="6" /><circle cx="8" cy="24" r="5" /><circle cx="24" cy="24" r="6" /><circle cx="40" cy="24" r="7" /><circle cx="8" cy="40" r="6" /><circle cx="24" cy="40" r="7" /></g>
      <circle cx="40" cy="40" r="8" fill="#FFCD00" />
    </svg>
  );
}

/** Ảnh trong khung 16:9: nền mờ + ảnh trọn khung (ảnh dọc / vuông không bị cắt mất người) */
function Stage({ img, alt, onZoom }: { img: ProgramImage; alt: string; onZoom: () => void }) {
  return (
    <button type="button" className="tr-stage" onClick={onZoom} aria-label={`Xem ảnh lớn: ${img.caption || alt}`}>
      {/* eslint-disable-next-line @next/next/no-img-element */}
      <img className="bg" src={img.src} alt="" aria-hidden="true" loading="lazy" decoding="async" />
      {/* eslint-disable-next-line @next/next/no-img-element */}
      <img className="fg" src={img.src} alt={img.caption || alt} loading="lazy" decoding="async" />
      <span className="tr-zoom" aria-hidden="true">
        <svg viewBox="0 0 24 24" width="16" height="16"><path d="M15 3h6v6M9 21H3v-6M21 3l-7 7M3 21l7-7" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" /></svg>
      </span>
    </button>
  );
}

function Slide({ p, onZoom }: { p: TrainingProgram; onZoom: (p: TrainingProgram, i: number) => void }) {
  const [i, setI] = useState(0);
  const up = p.status === "upcoming";
  const img = p.images[i];
  return (
    <article className="tr-slide" aria-roledescription="slide" aria-label={p.title}>
      <div>
        {up && !p.images.length ? (
          <div className="tr-stage tr-soon">
            <div className="tr-soon-in">
              <div className="org">{p.org}</div>
              <strong>COMING SOON</strong>
              <small>{p.event_date ? `Dự kiến ${fmtDate(p.event_date)}` : "Chương trình đào tạo sắp triển khai"}</small>
            </div>
          </div>
        ) : img ? (
          <Stage img={img} alt={p.title} onZoom={() => onZoom(p, i)} />
        ) : (
          <div className="tr-stage tr-ph">Hình ảnh đang được cập nhật</div>
        )}
        {p.images.length > 1 ? (
          <div className="tr-thumbs" role="group" aria-label="Ảnh của chương trình">
            {p.images.map((m, k) => (
              <button key={m.src} type="button" aria-label={`Ảnh ${k + 1}: ${m.caption}`} aria-current={k === i} onClick={() => setI(k)}>
                {/* eslint-disable-next-line @next/next/no-img-element */}
                <img src={m.src} alt="" loading="lazy" decoding="async" />
              </button>
            ))}
          </div>
        ) : null}
        {img?.caption ? <p className="tr-caption">{img.caption}</p> : null}
      </div>
      <div className="tr-slide-info">
        <span className={up ? "tr-status up" : "tr-status done"}>{up ? "Sắp triển khai" : "Đã triển khai"}</span>
        <div className="tr-org">{p.org}</div>
        <h3>{p.title}</h3>
        {p.excerpt ? <p>{p.excerpt}</p> : null}
        <div className="tr-tags">
          {p.category ? <span className="tr-tag">{p.category}</span> : null}
          {p.event_date ? <span className="tr-tag">{fmtDate(p.event_date)}</span> : null}
          {p.images.length > 1 ? <span className="tr-tag">{p.images.length} ảnh</span> : null}
        </div>
        <a className="link-arrow tr-readmore" href={articleHref({ section: TRAINING_SECTION, slug: p.slug })}>
          Đọc bài viết <svg className="icon" style={{ width: 16, height: 16 }} aria-hidden="true"><use href="#i-arrow" /></svg>
        </a>
      </div>
    </article>
  );
}

export default function ProgramLibrary({ programs }: { programs: TrainingProgram[] }) {
  const [active, setActive] = useState(0);
  const [box, setBox] = useState<{ p: TrainingProgram; i: number } | null>(null);
  const track = useRef<HTMLDivElement>(null);
  const strip = useRef<HTMLDivElement>(null);
  const lock = useRef(false); // đang cuộn theo lệnh (bấm nút / tự chạy) → bỏ qua sự kiện cuộn
  const paused = useRef(false);
  const closeBtn = useRef<HTMLButtonElement>(null);
  const n = programs.length;

  const go = useCallback((idx: number) => {
    const t = track.current;
    if (!t) return;
    const i = (idx + n) % n;
    setActive(i);
    lock.current = true;
    t.scrollTo({ left: i * t.clientWidth, behavior: "smooth" });
    window.setTimeout(() => (lock.current = false), 700);
  }, [n]);

  // dải chọn: cuộn mục đang chọn vào giữa (chỉ cuộn ngang trong dải, không kéo cả trang)
  useEffect(() => {
    const s = strip.current;
    const b = s?.querySelector<HTMLElement>(`[data-i="${active}"]`);
    if (s && b) s.scrollTo({ left: b.offsetLeft - s.offsetLeft - (s.clientWidth - b.offsetWidth) / 2, behavior: "smooth" });
  }, [active]);

  // vuốt / cuộn tay → cập nhật mục đang xem
  const onScroll = () => {
    const t = track.current;
    if (!t || lock.current || !t.clientWidth) return;
    const i = Math.round(t.scrollLeft / t.clientWidth);
    if (i !== active && i >= 0 && i < n) setActive(i);
  };

  // tự chạy liên tục, quay vòng; tắt khi người dùng chọn giảm chuyển động
  useEffect(() => {
    if (n < 2 || window.matchMedia("(prefers-reduced-motion: reduce)").matches) return;
    const id = window.setInterval(() => {
      if (paused.current || document.hidden || box) return;
      const t = track.current;
      if (!t) return;
      const r = t.getBoundingClientRect();
      if (r.bottom < 0 || r.top > window.innerHeight) return; // không nằm trong màn hình
      go(active + 1);
    }, DWELL);
    return () => window.clearInterval(id);
  }, [active, n, box, go]);

  // lightbox: Esc để đóng, mũi tên chuyển ảnh
  useEffect(() => {
    if (!box) return;
    closeBtn.current?.focus();
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") setBox(null);
      if (e.key === "ArrowRight") setBox((b) => (b ? { ...b, i: (b.i + 1) % b.p.images.length } : b));
      if (e.key === "ArrowLeft") setBox((b) => (b ? { ...b, i: (b.i - 1 + b.p.images.length) % b.p.images.length } : b));
    };
    document.addEventListener("keydown", onKey);
    const prev = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    return () => {
      document.removeEventListener("keydown", onKey);
      document.body.style.overflow = prev;
    };
  }, [box]);

  const pause = { onMouseEnter: () => (paused.current = true), onMouseLeave: () => (paused.current = false), onFocus: () => (paused.current = true), onBlur: () => (paused.current = false) };
  const shown = box ? box.p.images[box.i] : null;

  return (
    <div {...pause} onTouchStart={() => (paused.current = true)}>
      <div className="tr-ghead">
        <div>
          <div className="tr-eyebrow">Thư viện chương trình</div>
          <h2 id="h-lib">Các chương trình đào tạo đã và sắp triển khai</h2>
        </div>
        <span className="tr-count" aria-live="polite">{active + 1} / {n}</span>
        <div className="tr-arrows">
          <button type="button" aria-label="Chương trình trước" onClick={() => go(active - 1)}>‹</button>
          <button type="button" aria-label="Chương trình sau" onClick={() => go(active + 1)}>›</button>
        </div>
      </div>

      <div
        className="tr-track"
        ref={track}
        tabIndex={0}
        aria-label="Thư viện chương trình, dùng phím mũi tên để chuyển"
        onScroll={onScroll}
        onKeyDown={(e) => {
          if (e.key === "ArrowRight") { e.preventDefault(); go(active + 1); }
          if (e.key === "ArrowLeft") { e.preventDefault(); go(active - 1); }
        }}
      >
        {programs.map((p) => <Slide key={p.slug} p={p} onZoom={(pp, i) => setBox({ p: pp, i })} />)}
      </div>

      <div className="tr-strip" ref={strip} role="group" aria-label="Chọn doanh nghiệp hoặc chương trình">
        {programs.map((p, i) => (
          <button key={p.slug} type="button" data-i={i} aria-pressed={i === active} onClick={() => go(i)}>
            <span className="ic"><Dots /></span>
            <span>
              <b>{p.org}</b>
              <small>{p.status === "upcoming" ? <span className="badge">Sắp triển khai</span> : p.category || "Đã triển khai"}</small>
            </span>
          </button>
        ))}
      </div>

      {box && shown ? (
        <div className="tr-lb" role="dialog" aria-modal="true" aria-label="Xem ảnh lớn" onClick={(e) => e.target === e.currentTarget && setBox(null)}>
          <button ref={closeBtn} type="button" className="tr-lb-x" aria-label="Đóng" onClick={() => setBox(null)}>✕</button>
          {box.p.images.length > 1 ? (
            <>
              <button type="button" className="tr-lb-nav prev" aria-label="Ảnh trước" onClick={() => setBox({ ...box, i: (box.i - 1 + box.p.images.length) % box.p.images.length })}>‹</button>
              <button type="button" className="tr-lb-nav next" aria-label="Ảnh sau" onClick={() => setBox({ ...box, i: (box.i + 1) % box.p.images.length })}>›</button>
            </>
          ) : null}
          <figure>
            {/* eslint-disable-next-line @next/next/no-img-element */}
            <img src={shown.src} alt={shown.caption || box.p.title} />
            <figcaption>{shown.caption}{box.p.images.length > 1 ? ` · ${box.i + 1}/${box.p.images.length}` : ""}</figcaption>
          </figure>
        </div>
      ) : null}
    </div>
  );
}
