"use client";

import Link from "next/link";
import { type FormEvent, useState } from "react";

import AuthCard from "@/components/auth/AuthCard";
import { authPost } from "@/lib/account";

export default function ForgotPage() {
  const [msg, setMsg] = useState<{ ok: boolean; text: string } | null>(null);
  const [busy, setBusy] = useState(false);

  async function onSubmit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    setBusy(true);
    const r = await authPost<{ message?: string }>("/api/auth/forgot", { email: String(new FormData(e.currentTarget).get("email")) });
    setMsg(r.ok ? { ok: true, text: r.data.message ?? "Đã gửi liên kết đặt lại mật khẩu." } : { ok: false, text: r.data.detail || "Có lỗi xảy ra, vui lòng thử lại." });
    setBusy(false);
  }

  return (
    <AuthCard title="Quên mật khẩu" sub="Nhập email tài khoản, chúng tôi gửi liên kết đặt lại mật khẩu.">
      {msg ? <div className={msg.ok ? "adm-alert ok" : "adm-alert"} role="status">{msg.text}</div> : null}
      <form className="auth-form" onSubmit={onSubmit}>
        <div className="adm-field">
          <label htmlFor="email">Email</label>
          <input className="adm-input" id="email" name="email" type="email" autoComplete="email" required autoFocus />
        </div>
        <button className="adm-btn primary auth-wide" disabled={busy}>{busy ? "Đang gửi…" : "Gửi liên kết"}</button>
      </form>
      <p className="muted auth-foot">Tài khoản đăng ký bằng Google cũng đặt được mật khẩu theo cách này.</p>
      <Link href="/dang-nhap" className="muted" style={{ textAlign: "center" }}>← Quay lại đăng nhập</Link>
    </AuthCard>
  );
}
