"use client";

import { type FormEvent, useEffect, useState } from "react";

interface Draft {
  subject: string;
  body: string;
  follow_up: string;
  tips: string[];
  left: number;
}

interface Meta {
  enabled: boolean;
  left: number;
  logged_in: boolean;
}

const CHANNELS = [["email", "Email"], ["zalo", "Tin Zalo"]] as const;
const TONES = [["formal", "Trang trọng"], ["friendly", "Thân thiện"]] as const;
const GOALS = [["meeting", "Hẹn gọi / gặp ngắn"], ["quote", "Mời nhận báo giá, hàng mẫu"], ["intro", "Xin đầu mối phụ trách"]] as const;

function Seg<T extends string>({ label, value, options, onChange }: { label: string; value: T; options: readonly (readonly [T, string])[]; onChange: (v: T) => void }) {
  return (
    <div className="tl-field">
      <span>{label}</span>
      <div className="tl-seg" role="radiogroup" aria-label={label}>
        {options.map(([v, l]) => <button key={v} type="button" role="radio" aria-checked={value === v} onClick={() => onChange(v)}>{l}</button>)}
      </div>
    </div>
  );
}

function Copy({ text }: { text: string }) {
  const [done, setDone] = useState(false);
  return (
    <button type="button" className="btn btn-outline btn-sm" onClick={() => navigator.clipboard.writeText(text).then(() => { setDone(true); setTimeout(() => setDone(false), 1_500); })}>
      {done ? "Đã chép ✓" : "Chép"}
    </button>
  );
}

/** AI viết tin chào hàng lần đầu (email / Zalo) + tin nhắc lại. Giới hạn lượt theo ngày (máy chủ kiểm). */
export default function WriterTool() {
  const [meta, setMeta] = useState<Meta | null>(null);
  const [channel, setChannel] = useState<"email" | "zalo">("email");
  const [tone, setTone] = useState<"formal" | "friendly">("formal");
  const [goal, setGoal] = useState<"meeting" | "quote" | "intro">("meeting");
  const [seller, setSeller] = useState("");
  const [buyer, setBuyer] = useState("");
  const [highlight, setHighlight] = useState("");
  const [draft, setDraft] = useState<Draft | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    fetch("/api/tools/meta", { credentials: "same-origin" }).then((r) => (r.ok ? r.json() : null)).then((m) => m && setMeta(m.email_writer)).catch(() => undefined);
  }, []);

  async function write(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError("");
    try {
      const r = await fetch("/api/tools/email-writer", {
        method: "POST", credentials: "same-origin", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ channel, tone, goal, seller, buyer, highlight }),
      });
      const j = await r.json().catch(() => ({}));
      if (r.status === 429) setMeta((m) => (m ? { ...m, left: 0 } : m));
      if (!r.ok) throw new Error(typeof j.detail === "string" ? j.detail : "Chưa viết được, bạn kiểm tra lại thông tin nhé.");
      setDraft(j);
      setMeta((m) => (m ? { ...m, left: j.left } : m));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Không kết nối được máy chủ.");
    } finally {
      setBusy(false);
    }
  }

  if (meta && !meta.enabled) return <p className="tl-verdict">Công cụ AI đang tạm tắt, bạn quay lại sau nhé.</p>;
  const out = meta?.left === 0;
  const login = `/dang-nhap?next=${encodeURIComponent("/cong-cu/viet-email-chao-hang")}`;

  return (
    <div className="tl-tool tl-split">
      <form className="tl-form" onSubmit={write}>
        <Seg label="Kênh gửi" value={channel} options={CHANNELS} onChange={setChannel} />
        <Seg label="Giọng văn" value={tone} options={TONES} onChange={setTone} />
        <Seg label="Mục tiêu" value={goal} options={GOALS} onChange={setGoal} />
        <label className="tl-field"><span>Bạn bán gì? (doanh nghiệp, sản phẩm)</span>
          <textarea rows={2} value={seller} onChange={(e) => setSeller(e.target.value)} maxLength={300} required minLength={3} placeholder="VD: Xưởng thùng carton ở Bắc Ninh, giao trong 48 giờ" /></label>
        <label className="tl-field"><span>Khách hàng muốn chào</span>
          <textarea rows={2} value={buyer} onChange={(e) => setBuyer(e.target.value)} maxLength={300} required minLength={3} placeholder="VD: Nhà máy điện tử FDI ở KCN Yên Phong, cần thùng đóng gói" /></label>
        <label className="tl-field"><span>Điểm mạnh / ưu đãi (không bắt buộc)</span>
          <input value={highlight} onChange={(e) => setHighlight(e.target.value)} maxLength={300} placeholder="VD: đã cung cấp cho 3 nhà máy Hàn Quốc, miễn phí hàng mẫu" /></label>
        {out ? (
          <p className="tl-verdict">
            Bạn đã dùng hết lượt viết bằng AI hôm nay.{meta?.logged_in ? "" : <> <a href={login}>Đăng nhập</a> để có thêm lượt.</>}
          </p>
        ) : (
          <button className="btn btn-primary" disabled={busy}>{busy ? "AI đang viết…" : "Viết tin chào hàng"}</button>
        )}
        {meta && !out ? <small className="tl-hint">Còn {meta.left} lượt hôm nay{meta.logged_in ? "" : " · đăng nhập để có 10 lượt / ngày"}.</small> : null}
        {error ? <p className="tl-err" role="alert">{error}</p> : null}
      </form>
      <div className="tl-panel">
        {draft ? (
          <div className="tl-draft">
            {draft.subject ? <div className="tl-draft-part"><div className="hd"><b>Tiêu đề</b><Copy text={draft.subject} /></div><p>{draft.subject}</p></div> : null}
            <div className="tl-draft-part"><div className="hd"><b>{channel === "email" ? "Nội dung email" : "Tin Zalo"}</b><Copy text={draft.body} /></div><p>{draft.body}</p></div>
            {draft.follow_up ? <div className="tl-draft-part"><div className="hd"><b>Tin nhắc lại sau 3–5 ngày</b><Copy text={draft.follow_up} /></div><p>{draft.follow_up}</p></div> : null}
            {draft.tips.length ? <ul className="tl-tips">{draft.tips.map((t) => <li key={t}>{t}</li>)}</ul> : null}
            <small className="tl-hint">AI có thể viết chưa chuẩn — đọc lại và điền các chỗ [trong ngoặc] trước khi gửi.</small>
          </div>
        ) : (
          <p className="tl-empty">Điền thông tin bên cạnh, AI viết tin chào hàng lần đầu và tin nhắc lại cho bạn.</p>
        )}
      </div>
    </div>
  );
}
