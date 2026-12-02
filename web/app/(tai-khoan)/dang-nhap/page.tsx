"use client";

import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { type FormEvent, Suspense, useEffect, useState } from "react";

import AuthCard from "@/components/auth/AuthCard";
import GoogleButton from "@/components/auth/GoogleButton";
import { type AuthMe, LOGIN_ERRORS, authPost, fetchMe, logout, nextStep, safeNext, signupUrl } from "@/lib/account";

/** Đăng nhập 1 lần cho mọi cổng (thành viên, đối tác). ?next= trang quay lại; ?loi= lỗi từ đăng nhập Google. */
function Login() {
  const params = useSearchParams();
  const next = safeNext(params.get("next"));
  // đến từ "Dùng mã ngay" của popup khuyến mãi (…/nap-tien?ma=MA): báo rõ vì sao cần đăng nhập
  const promo = /[?&]ma=([A-Za-z0-9_-]{1,30})/.exec(next)?.[1]?.toUpperCase();
  const [error, setError] = useState(() => LOGIN_ERRORS[params.get("loi") ?? ""] ?? "");
  const [busy, setBusy] = useState(false);
  const [me, setMe] = useState<AuthMe | null>(null);

  useEffect(() => {
    fetchMe().then(setMe);
  }, []);

  async function onSubmit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const f = new FormData(e.currentTarget);
    setBusy(true);
    setError("");
    const r = await authPost<{ redirect?: string }>("/api/auth/login", { email: String(f.get("email")), password: String(f.get("password")), next });
    if (r.ok) {
      location.href = r.data.redirect || "/";
      return;
    }
    setError(r.data.detail || "Không đăng nhập được. Vui lòng thử lại.");
    setBusy(false);
  }

  if (me?.user && !params.get("loi")) {
    const step = nextStep(me);
    return (
      <AuthCard title="Bạn đã đăng nhập" sub={<>Tài khoản <b>{me.user.email}</b></>}>
        <a className="adm-btn primary auth-wide" href={next || step.href}>{next ? "Tiếp tục" : step.label}</a>
        {me.member?.active && me.partner?.active ? <a className="adm-btn auth-wide" href="/doi-tac/tong-quan">Cổng đối tác</a> : null}
        <button type="button" className="auth-link" onClick={() => logout().then(() => location.reload())}>Đăng nhập tài khoản khác</button>
      </AuthCard>
    );
  }

  return (
    <AuthCard title="Đăng nhập LeadScan" sub="Một tài khoản cho cổng thành viên và cổng đối tác">
      {promo ? <div className="adm-alert ok" role="status">Đăng nhập để dùng mã khuyến mãi <b>{promo}</b> — mã sẽ được áp dụng sẵn khi bạn thanh toán.</div> : null}
      {error ? <div className="adm-alert" role="alert">{error}</div> : null}
      <GoogleButton next={next || undefined} divider="hoặc đăng nhập bằng email" />
      <form className="auth-form" onSubmit={onSubmit}>
        <div className="adm-field">
          <label htmlFor="email">Email</label>
          <input className="adm-input" id="email" name="email" type="email" autoComplete="username" required autoFocus />
        </div>
        <div className="adm-field">
          <label htmlFor="password" style={{ display: "flex", justifyContent: "space-between" }}>
            Mật khẩu <Link href="/quen-mat-khau" style={{ color: "var(--brand-600)", fontWeight: 500 }}>Quên mật khẩu?</Link>
          </label>
          <input className="adm-input" id="password" name="password" type="password" autoComplete="current-password" required />
        </div>
        <button className="adm-btn primary auth-wide" type="submit" disabled={busy}>{busy ? "Đang đăng nhập…" : promo ? "Đăng nhập và dùng mã" : "Đăng nhập"}</button>
      </form>
      <p className="muted auth-foot">
        Chưa có tài khoản? <a href={signupUrl(next.startsWith("/doi-tac") ? "doi-tac" : undefined, next)}>Đăng ký miễn phí</a>
      </p>
    </AuthCard>
  );
}

export default function LoginPage() {
  return (
    <Suspense>
      <Login />
    </Suspense>
  );
}
