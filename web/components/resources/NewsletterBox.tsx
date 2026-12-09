"use client";

import { type FormEvent, useState } from "react";

/** Ô đăng ký Bản tin LeadScan (sáng thứ Hai): khách nhận email xác nhận; email tài khoản đã xác minh nhận ngay. */
export default function NewsletterBox({ source }: { source: string }) {
  const [email, setEmail] = useState("");
  const [trap, setTrap] = useState("");
  const [state, setState] = useState<"" | "busy" | "pending" | "active">("");
  const [error, setError] = useState("");

  async function submit(e: FormEvent) {
    e.preventDefault();
    setState("busy");
    setError("");
    try {
      const r = await fetch("/api/newsletter/subscribe", {
        method: "POST", credentials: "same-origin", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ email, source, website_url: trap }),
      });
      const j = await r.json().catch(() => ({}));
      if (!r.ok) throw new Error(typeof j.detail === "string" ? j.detail : "Email chưa đúng, bạn kiểm tra lại nhé.");
      setState(j.status);
    } catch (err) {
      setState("");
      setError(err instanceof Error ? err.message : "Không kết nối được máy chủ.");
    }
  }

  return (
    <section className="nl-box" aria-label="Đăng ký bản tin">
      <div>
        <b>Bản tin LeadScan mỗi sáng thứ Hai</b>
        <span>5 cơ hội kinh doanh mới đã xác minh, 1 tài liệu đáng đọc và công cụ miễn phí của tuần. Huỷ bất cứ lúc nào.</span>
      </div>
      {state === "pending" ? <p className="nl-ok">✓ Đã gửi email xác nhận — bấm link trong email để bắt đầu nhận bản tin.</p>
        : state === "active" ? <p className="nl-ok">✓ Đã đăng ký — bản tin gửi tới email tài khoản của bạn.</p> : (
          <form onSubmit={submit}>
            <input type="email" required value={email} onChange={(e) => setEmail(e.target.value)} placeholder="Email công việc" aria-label="Email" maxLength={254} />
            <input className="nl-trap" tabIndex={-1} autoComplete="off" value={trap} onChange={(e) => setTrap(e.target.value)} aria-hidden="true" />
            <button className="btn btn-primary" disabled={state === "busy"}>{state === "busy" ? "Đang gửi…" : "Đăng ký"}</button>
          </form>
        )}
      {error ? <p className="nl-err" role="alert">{error}</p> : null}
    </section>
  );
}
