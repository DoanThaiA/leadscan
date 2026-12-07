"use client";

import { useEffect, useMemo, useRef, useState } from "react";

import { shrinkImage, type Gallery, type PhotoItem, type SearchResult } from "@/lib/event-photos";

const CONSENT_KEY = "ls-face-consent";
const RESULT_TTL = 50 * 60 * 1000; // link ảnh ký sẵn sống 1 giờ → giữ kết quả tìm trong tab tối đa 50 phút

type View = "all" | "mine";

/** Gọi API công khai của thư viện ảnh; lỗi → Error mang câu báo của server. */
async function call<T>(url: string, init?: RequestInit): Promise<T> {
  const r = await fetch(url, { cache: "no-store", ...init });
  const data = await r.json().catch(() => ({}));
  if (!r.ok) {
    const detail = typeof data?.detail === "string" ? data.detail : "";
    throw new Error(detail || (r.status === 413 ? "Ảnh quá lớn, hãy chọn ảnh khác." : "Có lỗi xảy ra, vui lòng thử lại."));
  }
  return data as T;
}

/**
 * Thư viện ảnh sự kiện — công khai, không cần đăng nhập, miễn phí: xem ảnh (bản xem trước có watermark), tìm ảnh của
 * mình bằng selfie, tải ảnh gốc. Chạy trên trang của sự kiện (leadscan.net hoặc cổng c89 / epc).
 */
export default function PhotoGallery({ slug, title }: { slug: string; title: string }) {
  const [view, setView] = useState<View>("all");
  const [category, setCategory] = useState("");
  const [page, setPage] = useState(1);
  const [gallery, setGallery] = useState<Gallery | null>(null);
  const [loadErr, setLoadErr] = useState("");
  const [result, setResult] = useState<SearchResult | null>(null);
  const [searching, setSearching] = useState(false);
  const [searchErr, setSearchErr] = useState("");
  const [consent, setConsent] = useState(false);
  const [open, setOpen] = useState<number | null>(null); // vị trí ảnh đang xem to trong danh sách hiện tại
  const [busyId, setBusyId] = useState<number | null>(null);
  const [toast, setToast] = useState("");
  const camera = useRef<HTMLInputElement>(null);
  const picker = useRef<HTMLInputElement>(null);
  const top = useRef<HTMLDivElement>(null);
  const base = `/api/events/${encodeURIComponent(slug)}/photos`;
  const storeKey = `ls-photo-search:${slug}`;

  useEffect(() => {
    setConsent(localStorage.getItem(CONSENT_KEY) === "1");
    // kết quả tìm gần nhất trong tab này (tải lại trang không phải chụp lại)
    try {
      const saved = JSON.parse(sessionStorage.getItem(storeKey) ?? "null") as { at: number; res: SearchResult } | null;
      if (saved && Date.now() - saved.at < RESULT_TTL) {
        setResult(saved.res);
        setView("mine");
      }
    } catch {}
  }, [storeKey]);

  // thư viện chung
  useEffect(() => {
    const p = new URLSearchParams();
    if (category) p.set("category", category);
    if (page > 1) p.set("page", String(page));
    call<Gallery>(`${base}?${p}`).then((g) => { setGallery(g); setLoadErr(""); }, (e: Error) => setLoadErr(e.message));
  }, [base, category, page]);

  const items: PhotoItem[] = useMemo(() => (view === "mine" ? result?.items ?? [] : gallery?.items ?? []), [view, result, gallery]);

  function flash(msg: string) {
    setToast(msg);
    setTimeout(() => setToast(""), 3500);
  }

  async function onSelfie(file: File | undefined) {
    if (!file) return;
    setSearchErr("");
    setSearching(true);
    try {
      const image = await shrinkImage(file);
      const res = await call<SearchResult>(`${base}/search`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ image }),
      });
      setResult(res);
      sessionStorage.setItem(storeKey, JSON.stringify({ at: Date.now(), res }));
      setView("mine");
      setOpen(null);
      top.current?.scrollIntoView({ behavior: "smooth", block: "start" });
    } catch (e) {
      setSearchErr(e instanceof Error ? e.message : "Không tìm được, vui lòng thử lại.");
    } finally {
      setSearching(false);
    }
  }

  function pick(kind: "camera" | "file") {
    if (!consent) {
      setSearchErr("Vui lòng tích ô đồng ý xử lý ảnh khuôn mặt trước.");
      return;
    }
    (kind === "camera" ? camera : picker).current?.click();
  }

  function clearResult() {
    sessionStorage.removeItem(storeKey);
    setResult(null);
    setView("all");
    setOpen(null);
  }

  async function download(p: PhotoItem) {
    setBusyId(p.id);
    try {
      const r = await call<{ url: string }>(`${base}/${p.id}/download`, { method: "POST" });
      location.href = r.url; // link ký sẵn 60 giây, Content-Disposition: attachment → trình duyệt tải về
    } catch (e) {
      flash(e instanceof Error ? e.message : "Không tải được ảnh.");
    } finally {
      setBusyId(null);
    }
  }

  // phím ← → Esc khi xem ảnh to
  useEffect(() => {
    if (open === null) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") setOpen(null);
      if (e.key === "ArrowRight") setOpen((i) => (i === null ? i : Math.min(items.length - 1, i + 1)));
      if (e.key === "ArrowLeft") setOpen((i) => (i === null ? i : Math.max(0, i - 1)));
    };
    window.addEventListener("keydown", onKey);
    document.body.style.overflow = "hidden";
    return () => {
      window.removeEventListener("keydown", onKey);
      document.body.style.overflow = "";
    };
  }, [open, items.length]);

  const current = open !== null ? items[open] : null;
  const sure = result?.items.filter((i) => i.sure) ?? [];
  const maybe = result?.items.filter((i) => !i.sure) ?? [];

  return (
    <div className="pg-wrap" ref={top}>
      <aside className="pg-finder" aria-label="Tìm ảnh của bạn">
        <h2>Tìm ảnh của bạn bằng selfie</h2>
        <p>Chụp hoặc tải lên 1 ảnh chân dung rõ mặt — hệ thống lọc ra những ảnh sự kiện có bạn.</p>
        {!gallery ? (
          <div className="pg-skel" />
        ) : gallery.search_block ? (
          <div className="ev-note">{gallery.search_block} Bạn vẫn xem và tải ảnh trong thư viện bên cạnh.</div>
        ) : (
          <>
            <label className="pg-consent">
              <input type="checkbox" checked={consent} onChange={(e) => { setConsent(e.target.checked); localStorage.setItem(CONSENT_KEY, e.target.checked ? "1" : "0"); }} />
              <span>Tôi đồng ý cho hệ thống dùng ảnh selfie để nhận diện khuôn mặt, chỉ nhằm tìm ảnh của tôi trong sự kiện này. Ảnh selfie và dữ liệu khuôn mặt của selfie không được lưu lại.</span>
            </label>
            <div className="pg-actions">
              <button className="btn btn-primary" onClick={() => pick("camera")} disabled={searching}>Chụp selfie ngay</button>
              <button className="btn btn-outline" onClick={() => pick("file")} disabled={searching}>Chọn ảnh từ máy</button>
            </div>
            <input ref={camera} type="file" accept="image/*" capture="user" hidden onChange={(e) => { onSelfie(e.target.files?.[0]); e.target.value = ""; }} />
            <input ref={picker} type="file" accept="image/*" hidden onChange={(e) => { onSelfie(e.target.files?.[0]); e.target.value = ""; }} />
            {searching ? <div className="pg-searching"><i />Đang nhận diện khuôn mặt…</div> : null}
            {searchErr ? <div className="ev-note warn">{searchErr}</div> : null}
            <ul className="pg-tips">
              <li>Chụp chính diện, đủ sáng, chỉ một mình bạn</li>
              <li>Bỏ kính râm, khẩu trang, mũ che mặt</li>
            </ul>
          </>
        )}
        <p className="pg-hint">Xem và tải ảnh gốc miễn phí, không cần đăng nhập.</p>
      </aside>

      <section className="pg-main">
        <div className="pg-tabs" role="tablist">
          <button role="tab" aria-selected={view === "all"} className={view === "all" ? "on" : ""} onClick={() => { setView("all"); setOpen(null); }}>
            Tất cả ảnh <span>{gallery?.total_all ?? "…"}</span>
          </button>
          {result ? (
            <button role="tab" aria-selected={view === "mine"} className={view === "mine" ? "on" : ""} onClick={() => { setView("mine"); setOpen(null); }}>
              Ảnh của bạn <span>{result.items.length}</span>
            </button>
          ) : null}
        </div>

        {view === "all" ? (
          <>
            {gallery?.categories.length ? (
              <div className="pg-cats">
                <button className={category === "" ? "on" : ""} onClick={() => { setCategory(""); setPage(1); }}>Tất cả <span>{gallery.total_all}</span></button>
                {gallery.categories.map((c) => (
                  <button key={c.name} className={category === c.name ? "on" : ""} onClick={() => { setCategory(c.name); setPage(1); }}>{c.name} <span>{c.count}</span></button>
                ))}
              </div>
            ) : null}
            {loadErr ? <div className="ev-note warn">{loadErr}</div> : null}
            {!gallery && !loadErr ? <div className="pg-grid">{Array.from({ length: 12 }, (_, i) => <div key={i} className="pg-skel tile" />)}</div> : null}
            {gallery && !gallery.items.length ? <p className="pg-empty">Chưa có ảnh nào. Ban tổ chức sẽ cập nhật ảnh sau sự kiện.</p> : null}
            <Grid items={gallery?.items ?? []} onOpen={setOpen} onDownload={download} busyId={busyId} />
            {gallery && gallery.pages > 1 ? (
              <nav className="pg-pager" aria-label="Phân trang">
                <button disabled={page <= 1} onClick={() => setPage(1)}>«</button>
                <button disabled={page <= 1} onClick={() => setPage(page - 1)}>‹</button>
                <span>Trang {gallery.page} / {gallery.pages}</span>
                <button disabled={page >= gallery.pages} onClick={() => setPage(page + 1)}>›</button>
                <button disabled={page >= gallery.pages} onClick={() => setPage(gallery.pages)}>»</button>
              </nav>
            ) : null}
          </>
        ) : result ? (
          <>
            <div className="pg-found">
              {result.items.length ? (
                <p>Tìm thấy <b>{sure.length}</b> ảnh chắc chắn có bạn{maybe.length ? <> và <b>{maybe.length}</b> ảnh có thể có bạn</> : null}.</p>
              ) : (
                <p>Chưa tìm thấy ảnh nào có bạn. Thử một ảnh selfie khác rõ mặt hơn, hoặc xem trong “Tất cả ảnh”.</p>
              )}
              {result.many_faces ? <p className="pg-hint">Ảnh selfie có nhiều người — hệ thống dùng khuôn mặt lớn nhất.</p> : null}
              <button className="pg-link" onClick={clearResult}>Xoá kết quả tìm</button>
            </div>
            {sure.length ? <Grid items={sure} offset={0} onOpen={setOpen} onDownload={download} busyId={busyId} /> : null}
            {maybe.length ? (
              <>
                <h3 className="pg-sub">Có thể là bạn</h3>
                <Grid items={maybe} offset={sure.length} onOpen={setOpen} onDownload={download} busyId={busyId} />
              </>
            ) : null}
          </>
        ) : null}
      </section>

      {current && open !== null ? (
        <div className="pg-lightbox" role="dialog" aria-modal="true" aria-label={`Ảnh ${open + 1} / ${items.length}`} onClick={() => setOpen(null)}>
          <div className="pg-lb-bar" onClick={(e) => e.stopPropagation()}>
            <span>{open + 1} / {items.length}{current.category ? ` · ${current.category}` : ""}</span>
            <div>
              <button className="btn btn-primary" onClick={() => download(current)} disabled={busyId === current.id}>Tải ảnh gốc</button>
              <button className="pg-lb-close" onClick={() => setOpen(null)} aria-label="Đóng">×</button>
            </div>
          </div>
          <button className="pg-lb-nav prev" disabled={open <= 0} onClick={(e) => { e.stopPropagation(); setOpen(open - 1); }} aria-label="Ảnh trước">‹</button>
          <img src={current.preview} alt={`${title} – ảnh ${open + 1}`} onClick={(e) => e.stopPropagation()} />
          <button className="pg-lb-nav next" disabled={open >= items.length - 1} onClick={(e) => { e.stopPropagation(); setOpen(open + 1); }} aria-label="Ảnh sau">›</button>
        </div>
      ) : null}
      {toast ? <div className="pg-toast" role="status">{toast}</div> : null}
    </div>
  );
}

function Grid({
  items,
  offset = 0,
  onOpen,
  onDownload,
  busyId,
}: {
  items: PhotoItem[];
  offset?: number;
  onOpen: (i: number) => void;
  onDownload: (p: PhotoItem) => void;
  busyId: number | null;
}) {
  if (!items.length) return null;
  return (
    <div className="pg-grid">
      {items.map((p, i) => (
        <figure key={p.id} className="pg-tile">
          <button className="pg-open" onClick={() => onOpen(offset + i)} aria-label={`Xem ảnh ${offset + i + 1}`}>
            <img src={p.thumb} alt="" loading="lazy" width={p.width ? 480 : undefined} height={p.width ? Math.round((480 * p.height) / p.width) : undefined} />
          </button>
          <button className="pg-dl" onClick={() => onDownload(p)} disabled={busyId === p.id} title="Tải ảnh gốc" aria-label="Tải ảnh gốc">
            <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 3v12m0 0-5-5m5 5 5-5M5 21h14" /></svg>
          </button>
          {p.sure === false ? <figcaption>Có thể là bạn</figcaption> : null}
        </figure>
      ))}
    </div>
  );
}
