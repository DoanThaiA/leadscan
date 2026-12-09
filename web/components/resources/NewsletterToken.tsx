"use client";

import { useState } from "react";

/** Trang xác nhận / huỷ bản tin từ link trong email. Phải bấm nút (POST) — máy quét link của hộp thư không tự xác nhận / huỷ hộ. */
export default function NewsletterToken({ mode, token }: { mode: "confirm" | "unsubscribe"; token: string }) {
  const [done, setDone] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(token ? "" : "Link thiếu mã — mở lại đúng link trong email nhé.");

  async function go() {
    setBusy(true);
    setError("");
    try {
      const r = await fetch(`/api/newsletter/${mode}`, {
        method: "POST", credentials: "same-origin", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ token }),
      });
      const j = await r.json().catch(() => ({}));
      if (!r.ok) throw new Error(typeof j.detail === "string" ? j.detail : "Link không hợp lệ.");
      setDone(j.email);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Không kết nối được máy chủ.");
    } finally {
      setBusy(false);
    }
  }

  const confirm = mode === "confirm";
  return (
    <div className="container nl-page">
      <h1>{confirm ? "Xác nhận nhận Bản tin LeadScan" : "Huỷ nhận Bản tin LeadScan"}</h1>
      {done ? (
        <>
          <p className="nl-ok">{confirm ? `✓ Đã xác nhận. ${done} sẽ nhận bản tin vào sáng thứ Hai.` : `✓ Đã huỷ. ${done} sẽ không nhận bản tin nữa.`}</p>
          <p><a className="link-arrow" href={confirm ? "/co-hoi" : "/tai-nguyen"}>{confirm ? "Xem cơ hội kinh doanh tuần này" : "Về Thư viện tài nguyên"}</a></p>
        </>
      ) : (
        <>
          <p>{confirm ? "Bấm nút để bắt đầu nhận bản tin mỗi sáng thứ Hai." : "Bấm nút để ngừng nhận bản tin. Bạn có thể đăng ký lại bất cứ lúc nào."}</p>
          <button className="btn btn-primary" onClick={go} disabled={busy || !token}>{busy ? "Đang xử lý…" : confirm ? "Xác nhận" : "Huỷ nhận bản tin"}</button>
        </>
      )}
      {error ? <p className="nl-err" role="alert">{error}</p> : null}
    </div>
  );
}
