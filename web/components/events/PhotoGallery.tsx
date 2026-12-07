"use client";

import { type FormEvent, useCallback, useEffect, useMemo, useRef, useState } from "react";

import { useSite } from "@/components/sites/SiteContext";
import { authPost } from "@/lib/account";
import { ApiError } from "@/lib/api";
import { fmtPoints, shrinkImage, type Gallery, type PhotoItem, type PhotoMe, type SearchResult } from "@/lib/event-photos";
import { errMsg, mapi } from "@/lib/member/api";
import { SITES } from "@/lib/sites";

const CONSENT_KEY = "ls-face-consent";

type View = "all" | "mine";

/**
 * Thư viện ảnh sự kiện: xem ảnh (có watermark), tìm ảnh của mình bằng selfie, tải ảnh gốc trừ điểm ví.
 * Chạy trên trang của sự kiện: leadscan.net hoặc cổng c89 / epc. Cổng không có trang /dang-nhap, /thanh-vien
 * → đăng nhập ngay trong khung tìm ảnh; nạp điểm thì mở trang ví trên leadscan.net.
 */
export default function PhotoGallery({ slug, title }: { slug: string; title: string }) {
  const portal = useSite().key !== "leadscan";
  const [view, setView] = useState<View>("all");
  const [category, setCategory] = useState("");
  const [page, setPage] = useState(1);
  const [gallery, setGallery] = useState<Gallery | null>(null);
  const [loadErr, setLoadErr] = useState("");
  const [me, setMe] = useState<PhotoMe | null>(null);
  const [result, setResult] = useState<SearchResult | null>(null);
  const [searching, setSearching] = useState(false);
  const [searchErr, setSearchErr] = useState("");
  const [consent, setConsent] = useState(false);
  const [open, setOpen] = useState<number | null>(null); // vị trí ảnh đang xem to trong danh sách hiện tại
  const [downloaded, setDownloaded] = useState<Set<number>>(new Set());
  const [balance, setBalance] = useState<number | null>(null);
  const [busyId, setBusyId] = useState<number | null>(null);
  const [toast, setToast] = useState("");
  const camera = useRef<HTMLInputElement>(null);
  const picker = useRef<HTMLInputElement>(null);
  const top = useRef<HTMLDivElement>(null);
  const base = `/api/events/${encodeURIComponent(slug)}/photos`;

  useEffect(() => {
    setConsent(localStorage.getItem(CONSENT_KEY) === "1");
  }, []);

  // thư viện chung
  useEffect(() => {
    const p = new URLSearchParams();
    if (category) p.set("category", category);
    if (page > 1) p.set("page", String(page));
    fetch(`${base}?${p}`, { cache: "no-store" })
      .then(async (r) => {
        if (!r.ok) throw new Error((await r.json().catch(() => ({})))?.detail ?? "Không tải được thư viện ảnh.");
        return r.json() as Promise<Gallery>;
      })
      .then((g) => { setGallery(g); setLoadErr(""); }, (e: Error) => setLoadErr(e.message));
  }, [base, category, page]);

  // trạng thái người xem (không dùng mapi để khách chưa đăng nhập không bị chuyển sang trang đăng nhập)
  const loadMe = useCallback(async () => {
    const r = await fetch(`${base}/me`, { cache: "no-store", credentials: "same-origin" });
    if (!r.ok) return;
    const m = (await r.json()) as PhotoMe;
    setMe(m);
    setBalance(m.balance);
    setDownloaded(new Set(m.downloaded));
    if (m.has_results) {
      try {
        const res = await mapi.get<SearchResult>(`/events/${encodeURIComponent(slug)}/face-search`);
        if (!res.none) {
          setResult(res);
          setView("mine");
        }
      } catch {}
    }
  }, [base, slug]);

  useEffect(() => {
    loadMe();
  }, [loadMe]);

  const items: PhotoItem[] = useMemo(() => (view === "mine" ? result?.items ?? [] : gallery?.items ?? []), [view, result, gallery]);
  const price = gallery?.price ?? me?.price ?? 0;
  const loginHref = typeof window === "undefined" ? "/dang-nhap" : `/dang-nhap?next=${encodeURIComponent(location.pathname)}`;
  const topupHref = portal ? `${SITES.leadscan.url}/thanh-vien/nap-tien` : "/thanh-vien/vi";
  const finder = useRef<HTMLElement>(null);

  function askLogin() {
    if (!portal) {
      location.href = loginHref;
      return;
    }
    finder.current?.scrollIntoView({ behavior: "smooth", block: "start" });
    finder.current?.querySelector<HTMLInputElement>("input[name=email]")?.focus();
    flash("Vui lòng đăng nhập để tải ảnh gốc.");
  }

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
      const res = await mapi.post<SearchResult>(`/events/${encodeURIComponent(slug)}/face-search`, { image });
      setResult(res);
      setView("mine");
      setOpen(null);
      top.current?.scrollIntoView({ behavior: "smooth", block: "start" });
    } catch (e) {
      setSearchErr(e instanceof Error && !(e instanceof ApiError) ? e.message : errMsg(e));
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

  async function forget() {
    if (!confirm("Xoá dữ liệu khuôn mặt bạn đã gửi cho sự kiện này? Muốn tìm lại sẽ phải chụp selfie mới.")) return;
    try {
      await mapi.del(`/events/${encodeURIComponent(slug)}/face-search`);
      setResult(null);
      setView("all");
      flash("Đã xoá dữ liệu khuôn mặt của bạn.");
    } catch (e) {
      flash(errMsg(e));
    }
  }

  async function download(p: PhotoItem) {
    if (!me?.logged_in) {
      askLogin();
      return;
    }
    const owned = downloaded.has(p.id);
    if (!owned && price > 0) {
      const bal = balance !== null ? `\nSố dư hiện tại: ${fmtPoints(balance)} điểm.` : "";
      if (!confirm(`Tải ảnh gốc (chất lượng đầy đủ, không watermark) sẽ trừ ${fmtPoints(price)} điểm.${bal}\nẢnh đã mua được tải lại miễn phí.`)) return;
    }
    setBusyId(p.id);
    try {
      const r = await mapi.post<{ url: string; charged: number; balance: number }>(`/event-photos/${p.id}/download`);
      setBalance(r.balance);
      setDownloaded((s) => new Set(s).add(p.id));
      if (result) setResult({ ...result, items: result.items.map((i) => (i.id === p.id ? { ...i, downloaded: true } : i)) });
      flash(r.charged ? `Đã trừ ${fmtPoints(r.charged)} điểm · còn ${fmtPoints(r.balance)} điểm` : "Đang tải lại ảnh đã mua (miễn phí)");
      location.href = r.url; // link ký sẵn 60 giây, Content-Disposition: attachment → trình duyệt tải về
    } catch (e) {
      if (e instanceof ApiError && e.status === 400 && /không đủ/i.test(e.message)) {
        if (confirm("Số dư điểm không đủ để tải ảnh. Đi tới trang nạp điểm?")) {
          if (portal) window.open(topupHref, "_blank", "noopener");
          else location.href = topupHref;
        }
      } else flash(errMsg(e));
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
      <aside className="pg-finder" aria-label="Tìm ảnh của bạn" ref={finder}>
        <h2>Tìm ảnh của bạn bằng selfie</h2>
        <p>Chụp hoặc tải lên 1 ảnh chân dung rõ mặt — hệ thống lọc ra những ảnh sự kiện có bạn.</p>
        {!gallery?.face_enabled ? (
          <div className="ev-note">Tính năng tìm bằng khuôn mặt chưa bật cho sự kiện này. Bạn vẫn xem và tải ảnh trong thư viện bên cạnh.</div>
        ) : !me ? (
          <div className="pg-skel" />
        ) : !me.logged_in ? (
          portal ? (
            <InlineLogin onDone={loadMe} />
          ) : (
          <>
            <a className="btn btn-primary pg-full" href={loginHref}>Đăng nhập để tìm ảnh</a>
            <p className="pg-hint">Dùng tài khoản LeadScan cùng email đã đăng ký vé. Khách mua vé được tặng sẵn tài khoản (mật khẩu là mã đăng ký trong email xác nhận).</p>
          </>
          )
        ) : !me.can_search ? (
          <div className="ev-note warn">{me.reason}</div>
        ) : (
          <>
            <label className="pg-consent">
              <input type="checkbox" checked={consent} onChange={(e) => { setConsent(e.target.checked); localStorage.setItem(CONSENT_KEY, e.target.checked ? "1" : "0"); }} />
              <span>Tôi đồng ý cho LeadScan dùng ảnh selfie để nhận diện khuôn mặt, chỉ nhằm tìm ảnh của tôi trong sự kiện này. Ảnh selfie không được lưu; dữ liệu khuôn mặt tự xoá sau 24 giờ.</span>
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
        {me?.logged_in ? (
          <div className="pg-wallet">
            <span>Số dư ví</span>
            <b>{balance !== null ? `${fmtPoints(balance)} điểm` : "—"}</b>
            <small>{price > 0 ? `Tải 1 ảnh gốc: ${fmtPoints(price)} điểm · ảnh đã mua tải lại miễn phí` : "Tải ảnh gốc miễn phí"}</small>
          </div>
        ) : null}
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
            <Grid items={gallery?.items ?? []} downloaded={downloaded} onOpen={setOpen} onDownload={download} busyId={busyId} price={price} />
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
              <button className="pg-link" onClick={forget}>Xoá dữ liệu khuôn mặt của tôi</button>
            </div>
            {sure.length ? <Grid items={sure} offset={0} downloaded={downloaded} onOpen={setOpen} onDownload={download} busyId={busyId} price={price} /> : null}
            {maybe.length ? (
              <>
                <h3 className="pg-sub">Có thể là bạn</h3>
                <Grid items={maybe} offset={sure.length} downloaded={downloaded} onOpen={setOpen} onDownload={download} busyId={busyId} price={price} />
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
              <button className="btn btn-primary" onClick={() => download(current)} disabled={busyId === current.id}>
                {downloaded.has(current.id) ? "Tải lại ảnh gốc" : price > 0 ? `Tải ảnh gốc · ${fmtPoints(price)} điểm` : "Tải ảnh gốc"}
              </button>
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
  downloaded,
  onOpen,
  onDownload,
  busyId,
  price,
}: {
  items: PhotoItem[];
  offset?: number;
  downloaded: Set<number>;
  onOpen: (i: number) => void;
  onDownload: (p: PhotoItem) => void;
  busyId: number | null;
  price: number;
}) {
  if (!items.length) return null;
  return (
    <div className="pg-grid">
      {items.map((p, i) => (
        <figure key={p.id} className="pg-tile">
          <button className="pg-open" onClick={() => onOpen(offset + i)} aria-label={`Xem ảnh ${offset + i + 1}`}>
            <img src={p.thumb} alt="" loading="lazy" width={p.width ? 480 : undefined} height={p.width ? Math.round((480 * p.height) / p.width) : undefined} />
          </button>
          <button
            className={`pg-dl${downloaded.has(p.id) ? " owned" : ""}`}
            onClick={() => onDownload(p)}
            disabled={busyId === p.id}
            title={downloaded.has(p.id) ? "Đã mua — tải lại miễn phí" : price > 0 ? `Tải ảnh gốc (${fmtPoints(price)} điểm)` : "Tải ảnh gốc"}
            aria-label="Tải ảnh gốc"
          >
            <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 3v12m0 0-5-5m5 5 5-5M5 21h14" /></svg>
          </button>
          {p.sure === false ? <figcaption>Có thể là bạn</figcaption> : null}
        </figure>
      ))}
    </div>
  );
}


/** Đăng nhập ngay trong khung tìm ảnh (cổng c89 / epc không có trang /dang-nhap). Cùng tài khoản LeadScan. */
function InlineLogin({ onDone }: { onDone: () => void }) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  async function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const f = new FormData(e.currentTarget);
    setBusy(true);
    setError("");
    const r = await authPost("/api/auth/login", { email: String(f.get("email")).trim(), password: String(f.get("password")) });
    setBusy(false);
    if (r.ok) onDone();
    else setError(r.data.detail || "Không đăng nhập được. Vui lòng thử lại.");
  }

  return (
    <form className="pg-login" onSubmit={submit}>
      <label>
        <span>Email đã đăng ký vé</span>
        <input name="email" type="email" autoComplete="username" required />
      </label>
      <label>
        <span>Mật khẩu</span>
        <input name="password" type="password" autoComplete="current-password" required />
      </label>
      {error ? <div className="ev-note warn" role="alert">{error}</div> : null}
      <button className="btn btn-primary pg-full" disabled={busy}>{busy ? "Đang đăng nhập…" : "Đăng nhập để tìm ảnh"}</button>
      <p className="pg-hint">Khách mua vé được tặng sẵn tài khoản LeadScan: mật khẩu là mã đăng ký trong email xác nhận.</p>
    </form>
  );
}
