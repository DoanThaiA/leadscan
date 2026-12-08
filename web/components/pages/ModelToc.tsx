"use client";

import { type MouseEvent, useEffect, useRef, useState } from "react";

/** Mục lục trang Mô hình: cột trái dính khi cuộn (màn hình rộng), dải chip cuộn ngang (màn hình hẹp); tô mục đang đọc. */
export default function ModelToc({ items, preview }: { items: { id: string; label: string; n: string }[]; preview?: boolean }) {
  const [cur, setCur] = useState(items[0]?.id ?? "");
  const chips = useRef<HTMLDivElement>(null);
  const ids = items.map((i) => i.id).join("|");

  useEffect(() => {
    const els = ids.split("|").map((id) => document.getElementById(id)).filter((e): e is HTMLElement => !!e);
    if (!els.length) return;
    const seen = new Map<string, boolean>();
    const io = new IntersectionObserver(
      (entries) => {
        for (const e of entries) seen.set(e.target.id, e.isIntersecting);
        const first = els.find((el) => seen.get(el.id));
        if (first) setCur(first.id);
      },
      { rootMargin: "-140px 0px -55% 0px" },
    );
    els.forEach((el) => io.observe(el));
    return () => io.disconnect();
  }, [ids]);

  // Dải chip trên mobile: giữ chip đang đọc trong khung nhìn
  useEffect(() => {
    const box = chips.current;
    const on = box?.querySelector<HTMLElement>(`[data-id="${CSS.escape(cur)}"]`);
    if (box && on) box.scrollTo({ left: on.offsetLeft - box.clientWidth / 2 + on.clientWidth / 2, behavior: "smooth" });
  }, [cur]);

  const go = (id: string) => (e: MouseEvent) => {
    if (preview) return;
    const el = document.getElementById(id);
    if (!el) return;
    e.preventDefault();
    el.scrollIntoView({ behavior: "smooth", block: "start" });
    history.replaceState(null, "", `#${id}`);
    setCur(id);
  };

  return (
    <>
      <nav className="mh-toc" aria-label="Mục lục mô hình">
        <p>Nội dung</p>
        <ol>
          {items.map((it) => (
            <li key={it.id}>
              <a href={`#${it.id}`} className={cur === it.id ? "on" : undefined} aria-current={cur === it.id ? "location" : undefined} onClick={go(it.id)}>
                <span>{it.n}</span>
                {it.label}
              </a>
            </li>
          ))}
        </ol>
      </nav>
      <div className="mh-chips" ref={chips} aria-hidden="true">
        {items.map((it) => (
          <a key={it.id} href={`#${it.id}`} data-id={it.id} className={cur === it.id ? "on" : undefined} onClick={go(it.id)} tabIndex={-1}>
            {it.label}
          </a>
        ))}
      </div>
    </>
  );
}
