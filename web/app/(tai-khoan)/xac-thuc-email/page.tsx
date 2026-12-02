"use client";

import { useSearchParams } from "next/navigation";
import { type FormEvent, Suspense, useCallback, useEffect, useState } from "react";

import AuthCard from "@/components/auth/AuthCard";
import { type AuthMe, SIGNUP_STEPS, authPost, fetchMe, here, loginUrl, logout, safeNext } from "@/lib/account";

type Status = { email: string; verified: boolean; resend_after: number };

/** Nhập mã 6 số gửi qua email. Xong → ?next= (vd /bat-dau…) hoặc trang mặc định của tài khoản. */
function Verify() {
  const params = useSearchParams();
  const next = safeNext(params.get("next"));
  const [me, setMe] = useState<AuthMe | null>(null);
  const [st, setSt] = useState<Status | null>(null);
  const [wait, setWait] = useState(0);
  const [msg, setMsg] = useState<{ ok: boolean; text: string } | null>(null);
  const [busy, setBusy] = useState(false);

  // Xong bước này: chưa có hồ sơ → chọn vai trò; có rồi → trang mặc định (vd cổng đối tác vừa được kích hoạt)
  const done = useCallback((m: AuthMe) => location.replace(next || (m.member || m.partner ? m.home : "/bat-dau")), [next]);

  useEffect(() => {
    fetchMe(true).then(async (m) => {
      if (!m.user) return location.replace(loginUrl(here()));
      if (m.user.email_verified) return done(m);
      setMe(m);
      const r = await fetch("/api/auth/verify-email", { cache: "no-store" });
      if (r.ok) {
        const s: Status = await r.json();
        setSt(s);
        setWait(s.resend_after);
      }
    });
  }, [done]);

  useEffect(() => {
    if (wait <= 0) return;
    const t = setTimeout(() => setWait((w) => w - 1), 1000);
    return () => clearTimeout(t);
  }, [wait]);

  async function onSubmit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const code = String(new FormData(e.currentTarget).get("code") ?? "").replace(/[^0-9]/g, "");
    if (code.length !== 6) return setMsg({ ok: false, text: "Mã xác thực gồm 6 chữ số." });
    setBusy(true);
    setMsg(null);
    const r = await authPost<AuthMe>("/api/auth/verify-email", { code });
    if (r.ok) return done(r.data);
    setMsg({ ok: false, text: r.data.detail || "Mã xác thực không đúng." });
    setBusy(false);
  }

  async function resend() {
    setMsg(null);
    const r = await authPost<{ resend_after?: number; email?: string }>("/api/auth/verify-email/send");
    if (r.ok) {
      setWait(r.data.resend_after ?? 60);
      setMsg({ ok: true, text: `Đã gửi mã mới tới ${r.data.email ?? st?.email}. Kiểm tra cả thư mục Spam / Quảng cáo.` });
    } else if (r.status === 409) fetchMe(true).then(done); // đã xác thực ở tab khác
    else setMsg({ ok: false, text: r.data.detail || "Chưa gửi được mã. Vui lòng thử lại." });
  }

  if (!me)
    return (
      <AuthCard title="Xác thực email">
        <p className="muted" role="status" style={{ textAlign: "center" }}>Đang tải…</p>
      </AuthCard>
    );
  return (
    <AuthCard
      title="Xác thực email"
      sub={<>Nhập mã 6 số LeadScan đã gửi tới <b>{st?.email ?? me.user?.email}</b></>}
      steps={me.member || me.partner ? undefined : [SIGNUP_STEPS, 1]}
    >
      {msg ? <div className={msg.ok ? "adm-alert ok" : "adm-alert"} role="status">{msg.text}</div> : null}
      <form className="auth-form" onSubmit={onSubmit}>
        <div className="adm-field">
          <label htmlFor="code">Mã xác thực</label>
          <input className="adm-input auth-code" id="code" name="code" inputMode="numeric" autoComplete="one-time-code" maxLength={6} placeholder="••••••" required autoFocus />
        </div>
        <button className="adm-btn primary auth-wide" type="submit" disabled={busy}>{busy ? "Đang kiểm tra…" : "Xác thực"}</button>
      </form>
      <p className="muted auth-foot">
        Không nhận được mã?{" "}
        {wait > 0 ? <>Gửi lại sau {wait} giây</> : <button type="button" className="auth-link" onClick={resend}>Gửi mã mới</button>}
      </p>
      <button type="button" className="auth-link" onClick={() => logout().then(() => location.replace("/dang-ky"))}>Dùng email khác</button>
    </AuthCard>
  );
}

export default function VerifyEmailPage() {
  return (
    <Suspense>
      <Verify />
    </Suspense>
  );
}
