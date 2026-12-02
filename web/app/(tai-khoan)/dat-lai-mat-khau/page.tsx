"use client";

import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { type FormEvent, Suspense, useState } from "react";

import AuthCard from "@/components/auth/AuthCard";
import { authPost } from "@/lib/account";

/** Mở từ link trong email (?token=…). Đặt mật khẩu xong → đăng nhập luôn, các phiên cũ bị đăng xuất. */
function Reset() {
  const token = useSearchParams().get("token") ?? "";
  const [err, setErr] = useState("");
  const [busy, setBusy] = useState(false);

  async function onSubmit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const f = new FormData(e.currentTarget);
    const password = String(f.get("password") ?? "");
    if (password.length < 8) return setErr("Mật khẩu cần ít nhất 8 ký tự.");
    if (password !== String(f.get("confirm") ?? "")) return setErr("Mật khẩu nhập lại không khớp.");
    setBusy(true);
    const r = await authPost<{ redirect?: string }>("/api/auth/reset", { token, password });
    if (r.ok) {
      location.href = r.data.redirect || "/";
      return;
    }
    setErr(r.data.detail || "Liên kết đặt lại mật khẩu không hợp lệ hoặc đã hết hạn.");
    setBusy(false);
  }

  if (!token)
    return (
      <AuthCard title="Liên kết không hợp lệ" sub="Liên kết đặt lại mật khẩu thiếu mã. Vui lòng mở lại link trong email hoặc yêu cầu link mới.">
        <Link className="adm-btn primary auth-wide" href="/quen-mat-khau">Gửi lại liên kết</Link>
      </AuthCard>
    );
  return (
    <AuthCard title="Đặt mật khẩu mới" sub="Mật khẩu dùng cho cả cổng thành viên và cổng đối tác.">
      {err ? (
        <div className="adm-alert" role="alert">
          {err} {err.includes("hết hạn") ? <Link href="/quen-mat-khau">Gửi link mới</Link> : null}
        </div>
      ) : null}
      <form className="auth-form" onSubmit={onSubmit}>
        <div className="adm-field">
          <label htmlFor="password">Mật khẩu mới (ít nhất 8 ký tự)</label>
          <input className="adm-input" id="password" name="password" type="password" autoComplete="new-password" required autoFocus />
        </div>
        <div className="adm-field">
          <label htmlFor="confirm">Nhập lại mật khẩu</label>
          <input className="adm-input" id="confirm" name="confirm" type="password" autoComplete="new-password" required />
        </div>
        <button className="adm-btn primary auth-wide" disabled={busy}>{busy ? "Đang lưu…" : "Đặt mật khẩu và đăng nhập"}</button>
      </form>
    </AuthCard>
  );
}

export default function ResetPage() {
  return (
    <Suspense>
      <Reset />
    </Suspense>
  );
}
