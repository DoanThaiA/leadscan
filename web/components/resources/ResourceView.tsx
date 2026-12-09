"use client";

import { useCallback, useEffect, useRef, useState } from "react";

import AskBox from "@/components/resources/AskBox";
import { track } from "@/lib/track";
import { type Anchor, anchorLabel, fmtPoints, fmtSize, paragraphs, type ResourceAsset, type ResourceDetail } from "@/lib/resources";

type Gate = null | "login" | "member" | "membership" | "balance" | "confirm";

/**
 * Phần thân trang tài liệu: video, tóm tắt, ý chính, bài học, con số, tệp tải về, khung mở khoá.
 * Máy chủ render sẵn bản công khai (SEO); trình duyệt tải lại kèm cookie để người đã mở khoá thấy toàn bộ.
 * Quay lại sau đăng nhập: ?mo=1 tự mở hộp xác nhận mở khoá, ?tai=<id> tự tải tệp. Từ kết quả tìm: ?t=<giây> video chạy từ mốc đó.
 */
export default function ResourceView({ initial }: { initial: ResourceDetail }) {
  const [r, setR] = useState(initial);
  const [gate, setGate] = useState<Gate>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [start, setStart] = useState<number | null>(null);
  const [wanted, setWanted] = useState<number | null>(null); // tệp bấm tải khi chưa đăng nhập → đăng nhập xong tự tải
  const playerRef = useRef<HTMLDivElement>(null);
  const gateRef = useRef<HTMLDivElement>(null);
  const path = `/tai-nguyen/${r.slug}`;

  const reload = useCallback(async () => {
    const res = await fetch(`/api/resources/${encodeURIComponent(initial.slug)}`, { credentials: "same-origin", cache: "no-store" });
    if (!res.ok) return null;
    const d = (await res.json()) as ResourceDetail;
    setR(d);
    return d;
  }, [initial.slug]);

  /** Bước tiếp theo để mở khoá, theo tình trạng người xem */
  const nextGate = (d: ResourceDetail): Gate =>
    !d.viewer.logged_in ? "login" : !d.viewer.is_member ? "member" : !d.viewer.membership_active ? "membership"
      : (d.viewer.balance ?? 0) < d.price_points ? "balance" : "confirm";

  function showGate(g: Gate) {
    setGate(g);
    setError("");
    requestAnimationFrame(() => gateRef.current?.scrollIntoView({ behavior: "smooth", block: "center" }));
  }

  /** Người xem bấm mở khoá (nút ở khung khoá / Hỏi AI) — đo "xem khung mở khoá → mở khoá" */
  function askUnlock() {
    track("unlock_click", { slug: r.slug });
    showGate(nextGate(r));
  }

  async function unlock() {
    setBusy(true);
    setError("");
    try {
      const res = await fetch(`/api/resources/${encodeURIComponent(r.slug)}/unlock`, {
        method: "POST", credentials: "same-origin", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ points: r.price_points }),
      });
      const j = await res.json().catch(() => ({}));
      if (res.status === 409) await reload(); // giá vừa đổi → hiện giá mới để xác nhận lại
      if (!res.ok) throw new Error(typeof j.detail === "string" ? j.detail : "Không mở khoá được, vui lòng thử lại.");
      await reload();
      setGate(null);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Không kết nối được máy chủ, vui lòng thử lại.");
    } finally {
      setBusy(false);
    }
  }

  async function download(a: ResourceAsset, d: ResourceDetail = r) {
    if (!d.viewer.logged_in) {
      setWanted(a.id);
      return showGate("login");
    }
    if (d.locked) return showGate(nextGate(d));
    setError("");
    try {
      const res = await fetch(`/api/resources/${encodeURIComponent(d.slug)}/files/${a.id}`, { method: "POST", credentials: "same-origin" });
      const j = await res.json().catch(() => ({}));
      if (!res.ok) throw new Error(typeof j.detail === "string" ? j.detail : "Không tải được tệp, vui lòng thử lại.");
      location.href = j.url;
    } catch (e) {
      setError(e instanceof Error ? e.message : "Không kết nối được máy chủ, vui lòng thử lại.");
    }
  }

  useEffect(() => {
    track("view", { slug: initial.slug }); // trước khi xoá tham số khỏi URL: giữ utm_source
    reload().then((d) => {
      if (!d) return;
      const sp = new URLSearchParams(location.search);
      const fileId = Number(sp.get("tai"));
      const t = Number(sp.get("t"));
      if (sp.has("mo") || fileId || sp.has("t")) history.replaceState(null, "", location.pathname);
      if (t > 0 && d.youtube_id) seek({ at: Math.floor(t), slide: null });
      if (sp.get("mo") === "1" && d.locked) showGate(nextGate(d));
      const asset = d.assets.find((a) => a.id === fileId);
      if (asset) download(asset, d);
    });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [reload]);

  /** Bấm mốc giây → video nhảy tới đúng chỗ */
  function seek(a: Anchor): boolean {
    if (a.at == null || !r.youtube_id) return false;
    track("play", { slug: r.slug });
    setStart(a.at);
    playerRef.current?.scrollIntoView({ behavior: "smooth", block: "start" });
    return true;
  }

  const mark = (a: Anchor) => {
    const label = anchorLabel(a);
    if (!label) return null;
    return a.at != null && r.youtube_id
      ? <button type="button" className="rs-mark" onClick={() => seek(a)} aria-label={`Xem video từ ${label}`}>▶ {label}</button>
      : <span className="rs-mark">{label}</span>;
  };

  const back = (q: string) => encodeURIComponent(q ? `${path}?${q}` : path);
  const hiddenLessons = r.lessons_total - r.lessons.length;

  return (
    <div className="rs-view">
      {r.youtube_id ? (
        <div className="rs-player" ref={playerRef}>
          <iframe
            key={start ?? "start"}
            src={`https://www.youtube-nocookie.com/embed/${r.youtube_id}?rel=0${start != null ? `&start=${start}&autoplay=1` : ""}`}
            title={r.title}
            allow="accelerometer; autoplay; clipboard-write; encrypted-media; gyroscope; picture-in-picture"
            allowFullScreen
            loading="lazy"
          />
        </div>
      ) : null}

      {r.summary ? (
        <section className="rs-sec" id="tom-tat">
          <h2>Tóm tắt</h2>
          {paragraphs(r.summary).map((p, i) => <p key={i}>{p}</p>)}
        </section>
      ) : null}

      {r.takeaways.length ? (
        <section className="rs-sec" id="y-chinh">
          <h2>Ý chính</h2>
          <ul className="rs-takeaways">{r.takeaways.map((t, i) => <li key={i}>{mark(t)}<span>{t.text}</span></li>)}</ul>
          <p className="rs-note">Tóm tắt của LeadScan, đối chiếu với bản ghi của tài liệu.</p>
        </section>
      ) : null}

      <AskBox slug={r.slug} enabled={r.ask.enabled} initialLeft={r.ask.left} loggedIn={r.viewer.logged_in} locked={r.locked}
        onSeek={seek} onUnlock={askUnlock} />

      {r.lessons_total ? (
        <section className="rs-sec">
          <h2>Playbook: {r.lessons_total} bài học</h2>
          <ol className="rs-lessons">
            {r.lessons.map((l, i) => (
              <li key={i} id={`bai-${i + 1}`}>
                <h3>{l.title}</h3>
                {paragraphs(l.body).map((p, j) => <p key={j}>{p}</p>)}
                {l.steps.length ? <ol className="steps">{l.steps.map((s, j) => <li key={j}>{s}</li>)}</ol> : null}
                {l.quote ? (
                  <blockquote>
                    “{l.quote}”
                    <span className="by">{l.quote_by ? <span>— {l.quote_by}</span> : null}{mark({ at: l.quote_at, slide: l.quote_slide })}</span>
                  </blockquote>
                ) : null}
                {l.apply ? <div className="apply"><b>Cách áp dụng · gợi ý của LeadScan</b>{paragraphs(l.apply).map((p, j) => <p key={j}>{p}</p>)}</div> : null}
              </li>
            ))}
          </ol>
        </section>
      ) : null}

      {r.locked ? (
        <div className="rs-gate" ref={gateRef}>
          <b>🔒 Mở khoá toàn bộ tài liệu — {fmtPoints(r.price_points)}</b>
          <span>
            {[hiddenLessons > 0 && `${hiddenLessons} bài học còn lại`, r.numbers_total > 0 && "con số đáng nhớ", r.caveats_total > 0 && "khi nào không áp dụng",
              r.assets.length > 0 && `${r.assets.length} tệp tải về`].filter(Boolean).join(" · ")}. Mở một lần, mọi tài khoản trong doanh nghiệp dùng được.
          </span>
          {gate === "login" ? (
            <div className="rs-gate-step">
              <span>Đăng nhập để tiếp tục.</span>
              <a className="btn btn-primary" href={`/dang-nhap?next=${back("mo=1")}`}>Đăng nhập</a>
              <a className="link-arrow" href={`/?next=${back("mo=1")}#dang-ky`}>Chưa có tài khoản? Đăng ký thành viên</a>
            </div>
          ) : gate === "member" ? (
            <div className="rs-gate-step">
              <span>Mở khoá bằng điểm dành cho thành viên doanh nghiệp.</span>
              <a className="btn btn-primary" href={`/bat-dau?vai-tro=thanh-vien&next=${back("mo=1")}`}>Tạo hồ sơ doanh nghiệp</a>
            </div>
          ) : gate === "membership" ? (
            <div className="rs-gate-step">
              <span>Thanh toán phí thành viên 89.000đ — được cộng đủ 89.000 điểm để dùng ngay.</span>
              <a className="btn btn-primary" href="/thanh-vien/nap-tien">Thanh toán phí thành viên</a>
            </div>
          ) : gate === "balance" ? (
            <div className="rs-gate-step">
              <span>Số dư hiện có {fmtPoints(r.viewer.balance ?? 0)}, cần {fmtPoints(r.price_points)}.</span>
              <a className="btn btn-primary" href="/thanh-vien/nap-tien">Nạp thêm điểm</a>
            </div>
          ) : gate === "confirm" ? (
            <div className="rs-gate-step">
              <span>Trừ {fmtPoints(r.price_points)} · số dư còn {fmtPoints((r.viewer.balance ?? 0) - r.price_points)}.</span>
              <button className="btn btn-primary" onClick={unlock} disabled={busy}>{busy ? "Đang mở khoá…" : "Xác nhận mở khoá"}</button>
              <button className="btn btn-outline" onClick={() => setGate(null)} disabled={busy}>Huỷ</button>
            </div>
          ) : (
            <button className="btn btn-primary" onClick={askUnlock}>Mở khoá bằng điểm</button>
          )}
          {error ? <p className="rs-err" role="alert">{error}</p> : null}
        </div>
      ) : null}

      {r.numbers.length ? (
        <section className="rs-sec" id="con-so">
          <h2>Con số đáng nhớ</h2>
          <div className="rs-numbers">{r.numbers.map((n, i) => <div key={i}><b>{n.value}</b><span>{n.label}</span>{mark(n)}</div>)}</div>
        </section>
      ) : null}

      {r.caveats.length ? (
        <section className="rs-sec" id="khong-ap-dung">
          <h2>Khi nào không áp dụng</h2>
          <ul className="rs-caveats">{r.caveats.map((c, i) => <li key={i}>{c}</li>)}</ul>
        </section>
      ) : null}

      {r.assets.length ? (
        <section className="rs-sec" id="tep-tai-ve">
          <h2>Tệp tải về</h2>
          <ul className="rs-files">
            {r.assets.map((a) => (
              <li key={a.id}>
                <span className="ext">{a.ext}</span>
                <span className="nm"><b>{a.title}</b><small>{fmtSize(a.size)}</small></span>
                <button className="btn btn-outline btn-sm" onClick={() => download(a)}>
                  {a.locked ? "🔒 Mở khoá để tải" : r.viewer.logged_in ? "Tải về" : "Đăng nhập để tải"}
                </button>
              </li>
            ))}
          </ul>
          {gate === "login" && !r.locked ? (
            <div className="rs-gate-step" ref={gateRef}>
              <span>Tạo tài khoản miễn phí (1 phút) hoặc đăng nhập để tải.</span>
              <a className="btn btn-primary" href={`/dang-nhap?next=${back(wanted ? `tai=${wanted}` : "")}`}>Đăng nhập</a>
              <a className="link-arrow" href={`/?next=${back(wanted ? `tai=${wanted}` : "")}#dang-ky`}>Tạo tài khoản miễn phí</a>
            </div>
          ) : null}
          {error && !r.locked ? <p className="rs-err" role="alert">{error}</p> : null}
        </section>
      ) : null}
    </div>
  );
}
