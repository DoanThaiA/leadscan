"use client";

import { type FormEvent, useState } from "react";

import { type Anchor, anchorLabel } from "@/lib/resources";
import { SITE_URL } from "@/lib/seo";

interface Source extends Anchor {
  n: number;
  label: string;
  section: string;
  ref: number | null;
  text: string;
}

interface AskResult {
  answer: string;
  answerable: boolean;
  sources: Source[];
  locked_hint: boolean;
  left: number;
}

/** Mục trên trang tài liệu (ResourceView) ứng với loại đoạn nguồn; phụ đề / bản ghi không có chỗ riêng → làm nổi đoạn trích. */
const SECTION_ANCHOR: Record<string, string> = { summary: "tom-tat", takeaway: "y-chinh", number: "con-so", caveat: "khong-ap-dung", slides: "tep-tai-ve" };

const SUGGESTIONS = ["Tóm tắt 3 việc cần làm ngay", "Áp dụng cho doanh nghiệp nhỏ thế nào?", "Sai lầm hay gặp là gì?"];

/**
 * Hỏi AI về tài liệu: trả lời chỉ từ phần người đọc được xem (máy chủ cắt), kèm nguồn bấm được (video nhảy tới mốc / cuộn tới bài học).
 * Hết lượt → mở sẵn câu hỏi ở ChatGPT / Claude (chỉ gửi câu hỏi + link trang công khai).
 */
export default function AskBox({
  slug, enabled, initialLeft, loggedIn, locked, onSeek, onUnlock,
}: {
  slug: string;
  enabled: boolean;
  initialLeft: number;
  loggedIn: boolean;
  locked: boolean;
  onSeek: (a: Anchor) => boolean; // false: không có video để tua
  onUnlock: () => void;
}) {
  const [q, setQ] = useState("");
  const [asked, setAsked] = useState("");
  const [res, setRes] = useState<AskResult | null>(null);
  const [left, setLeft] = useState(initialLeft);
  const [givenLeft, setGivenLeft] = useState(initialLeft);
  if (initialLeft !== givenLeft) {  // trang tải lại kèm cookie (bản máy chủ render tính theo IP máy chủ) → lấy số lượt thật
    setGivenLeft(initialLeft);
    setLeft(initialLeft);
  }
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [lit, setLit] = useState<number | null>(null); // nguồn vừa bấm
  if (!enabled) return null;

  async function ask(e?: FormEvent, text = q) {
    e?.preventDefault();
    const question = text.trim();
    if (question.length < 3 || busy) return;
    setBusy(true);
    setError("");
    setAsked(question);
    try {
      const r = await fetch(`/api/resources/${encodeURIComponent(slug)}/ask`, {
        method: "POST", credentials: "same-origin", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ question }),
      });
      const j = await r.json().catch(() => ({}));
      if (r.status === 429) setLeft(0);
      if (!r.ok) throw new Error(typeof j.detail === "string" ? j.detail : "Chưa hỏi được, bạn thử lại nhé.");
      setRes(j as AskResult);
      setLit(null);
      setLeft(j.left);
      setQ("");
    } catch (err) {
      setRes(null);
      setError(err instanceof Error ? err.message : "Không kết nối được máy chủ.");
    } finally {
      setBusy(false);
    }
  }

  /** Mở nguồn: mốc video → tua video; còn lại → cuộn tới mục trên trang (slide → tệp tải về). Không có chỗ để tới → làm nổi đoạn trích bên dưới. */
  function open(s: Source) {
    if (s.at != null && onSeek(s)) return;
    const id = s.section === "lesson" && s.ref != null ? `bai-${s.ref + 1}` : SECTION_ANCHOR[s.section];
    const el = (id && document.getElementById(id)) || document.getElementById(`nguon-${s.n}`);
    el?.scrollIntoView({ behavior: "smooth", block: "center" });
    setLit(s.n);
  }

  /** "… trước buổi gặp [1]." → chữ + nút nguồn nhỏ */
  const answer = (text: string) => text.split(/(\[\d+\])/).map((part, i) => {
    const s = res?.sources.find((x) => `[${x.n}]` === part);
    return s ? <button key={i} type="button" className="rs-cite" onClick={() => open(s)} title={s.label}>{s.n}</button> : part;
  });

  const outside = (base: string) => `${base}${encodeURIComponent(`${asked || q}\n\nTài liệu: ${SITE_URL}/tai-nguyen/${slug}`)}`;

  return (
    <section className="rs-sec rs-ask" aria-label="Hỏi AI về tài liệu này">
      <h2>Hỏi AI về tài liệu này</h2>
      <p className="rs-ask-sub">
        AI chỉ trả lời từ nội dung tài liệu{locked ? " — phần bạn đang xem được" : ""}, kèm nguồn để bạn kiểm lại.
        {" "}{left > 0 ? `Còn ${left} câu hỏi hôm nay.` : null}
      </p>
      {left > 0 ? (
        <>
          <form className="rs-ask-form" onSubmit={ask}>
            <input value={q} onChange={(e) => setQ(e.target.value)} maxLength={300} placeholder="VD: Cần chuẩn bị gì trước buổi audit?" aria-label="Câu hỏi" disabled={busy} />
            <button className="btn btn-primary" disabled={busy || q.trim().length < 3}>{busy ? "Đang trả lời…" : "Hỏi"}</button>
          </form>
          {!res && !busy ? (
            <div className="rs-ask-sug">{SUGGESTIONS.map((s) => <button key={s} type="button" onClick={() => ask(undefined, s)}>{s}</button>)}</div>
          ) : null}
        </>
      ) : (
        <div className="rs-ask-out">
          <span>Bạn đã dùng hết lượt hỏi AI hôm nay.{loggedIn ? "" : " Đăng nhập để có thêm lượt."}</span>
          {!loggedIn ? <a className="btn btn-primary btn-sm" href={`/dang-nhap?next=${encodeURIComponent(`/tai-nguyen/${slug}`)}`}>Đăng nhập</a> : null}
          <a className="link-arrow" href={outside("https://chatgpt.com/?q=")} target="_blank" rel="noopener noreferrer">Hỏi tiếp bằng ChatGPT</a>
          <a className="link-arrow" href={outside("https://claude.ai/new?q=")} target="_blank" rel="noopener noreferrer">Hỏi tiếp bằng Claude</a>
        </div>
      )}
      {error ? <p className="rs-err" role="alert">{error}</p> : null}
      {res ? (
        <div className="rs-ask-ans" aria-live="polite">
          <p className="q">{asked}</p>
          <p className={res.answerable ? "a" : "a muted"}>{answer(res.answer)}</p>
          {res.sources.length ? (
            <ul className="rs-ask-src">
              {res.sources.map((s) => (
                <li key={s.n} id={`nguon-${s.n}`} className={lit === s.n ? "lit" : undefined}>
                  <button type="button" onClick={() => open(s)}>
                    <b>[{s.n}] {s.label}{anchorLabel(s) ? ` · ${anchorLabel(s)}` : ""}</b> {s.text}
                  </button>
                </li>
              ))}
            </ul>
          ) : null}
          {res.locked_hint ? (
            <p className="rs-ask-lock">🔒 Phần đã khoá của tài liệu có thêm nội dung liên quan. <button type="button" onClick={onUnlock}>Mở khoá để xem</button></p>
          ) : null}
        </div>
      ) : null}
    </section>
  );
}
