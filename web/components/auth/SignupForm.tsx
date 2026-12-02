"use client";

import "./auth.css";

import { type FormEvent, type ReactNode, useEffect, useRef, useState } from "react";

import GoogleButton from "@/components/auth/GoogleButton";
import { type AuthMe, type Role, authPost, fetchMe, loginUrl, logout, nextStep, safeNext, startUrl, verifyUrl } from "@/lib/account";

type Errors = Record<string, string>;
const ORDER = ["full_name", "email", "password", "agree"];

/**
 * Bước 1 của đăng ký: tạo tài khoản LeadScan (Google, hoặc họ tên + email + mật khẩu) → /xac-thuc-email → /bat-dau.
 *
 * variant "card": trang /dang-ky (giao diện thẻ đăng nhập); "landing": khung #dang-ky ở trang chủ / trang đối tác.
 * role: vai trò định chọn ở /bat-dau sau khi tạo tài khoản. next: trang quay lại sau khi hoàn tất (vd /co-hoi/<mã>?mua=1).
 * Đã đăng nhập → hiện bước tiếp theo thay cho form.
 */
export default function SignupForm({ role, next: nextProp, variant, nextFromUrl }: { role?: Role; next?: string; variant: "card" | "landing"; nextFromUrl?: boolean }) {
  const formRef = useRef<HTMLFormElement>(null);
  const startedAt = useRef(0);
  const [me, setMe] = useState<AuthMe | null>(null);
  const [errors, setErrors] = useState<Errors>({});
  const [banner, setBanner] = useState<ReactNode>("");
  const [busy, setBusy] = useState(false);
  // nextFromUrl: khung đăng ký trên trang chủ đọc ?next= (vd /?next=/co-hoi/<mã>?mua=1#dang-ky từ nút "Mua")
  const [urlNext, setUrlNext] = useState("");
  const next = nextProp || urlNext || undefined;
  const after = startUrl(role, next); // sau khi có tài khoản → chọn vai trò / nhập hồ sơ

  useEffect(() => {
    startedAt.current = Date.now();
    fetchMe().then(setMe);
    if (nextFromUrl) setUrlNext(safeNext(new URLSearchParams(location.search).get("next")));
  }, [nextFromUrl]);

  function showErrors(er: Errors) {
    setErrors(er);
    const first = ORDER.find((n) => er[n]);
    const el = first ? formRef.current?.querySelector<HTMLElement>(`[name="${first}"]`) : null;
    el?.focus();
  }

  function clearError(e: FormEvent<HTMLFormElement>) {
    const name = (e.target as HTMLInputElement).name;
    if (name && errors[name]) setErrors(({ [name]: _, ...rest }) => rest);
  }

  async function onSubmit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    setBanner("");
    const f = new FormData(e.currentTarget);
    const v = (n: string) => String(f.get(n) ?? "").trim();
    const er: Errors = {};
    if (v("full_name").length < 2) er.full_name = "Vui lòng nhập họ và tên.";
    if (!/^[^\s@]+@[^\s@]+\.[^\s@]{2,}$/.test(v("email"))) er.email = "Email chưa đúng định dạng.";
    if (String(f.get("password") ?? "").length < 8) er.password = "Mật khẩu cần ít nhất 8 ký tự.";
    if (f.get("agree") === null) er.agree = "Bạn cần đồng ý Điều khoản sử dụng và Chính sách bảo mật.";
    if (Object.keys(er).length) return showErrors(er);

    setBusy(true);
    const r = await authPost("/api/auth/register", {
      full_name: v("full_name"), email: v("email"), password: String(f.get("password") ?? ""), agree: true,
      website_url: v("website_url"), elapsed_ms: Date.now() - startedAt.current,
    });
    if (r.ok) {
      location.href = verifyUrl(after); // nhập mã 6 số gửi qua email
      return;
    }
    if (r.data.fields && Object.keys(r.data.fields).length) showErrors(r.data.fields);
    setBanner(r.status === 409
      ? <>{r.data.detail} <a href={loginUrl(after)}>Đăng nhập</a></>
      : r.data.detail || "Không tạo được tài khoản. Vui lòng thử lại sau ít phút.");
    setBusy(false);
  }

  const card = variant === "card";
  const inv = (n: string) => (errors[n] ? { "aria-invalid": true as const, "aria-describedby": `se_${n}` } : {});
  const err = (n: string) =>
    card
      ? errors[n] ? <span className="auth-err" id={`se_${n}`}>{errors[n]}</span> : null
      : <span className={errors[n] ? "err show" : "err"} id={`se_${n}`}>{errors[n] ?? ""}</span>;

  if (me?.user) {
    const step = nextStep(me);
    const go = step.href === "/bat-dau" ? after : step.href;
    return (
      <div className={card ? "auth-done" : "reg-done show"} role="status">
        {card ? null : <div className="tick"><svg className="icon"><use href="#i-check" /></svg></div>}
        <h3>{step.pending ? "Còn 1 bước nữa" : "Bạn đã đăng nhập"}</h3>
        <p>
          Bạn đang đăng nhập bằng <b>{me.user.email}</b>.{" "}
          {me.user.email_verified ? (step.pending ? "Hoàn tất hồ sơ để bắt đầu sử dụng." : "") : "Xác thực email để tiếp tục."}
        </p>
        <a href={me.user.email_verified ? go : verifyUrl(go)} className={card ? "adm-btn primary auth-wide" : "btn btn-primary"}>
          {me.user.email_verified ? (step.pending ? "Hoàn tất hồ sơ" : step.label) : "Xác thực email"}
        </a>
        <button type="button" className="auth-link" onClick={() => logout().then(() => location.reload())}>Dùng tài khoản khác</button>
      </div>
    );
  }

  const fields = (
    <>
      <div className={card ? "adm-field" : "fld full"}>
        <label htmlFor="s_full_name">Họ và tên</label>
        <input className={card ? "adm-input" : undefined} type="text" id="s_full_name" name="full_name" maxLength={100} autoComplete="name" placeholder="Nguyễn Văn A" {...inv("full_name")} />
        {err("full_name")}
      </div>
      <div className={card ? "adm-field" : "fld full"}>
        <label htmlFor="s_email">Email</label>
        <input className={card ? "adm-input" : undefined} type="email" id="s_email" name="email" maxLength={150} autoComplete="email" placeholder="ten@congty.vn" {...inv("email")} />
        {err("email")}
      </div>
      <div className={card ? "adm-field" : "fld full"}>
        <label htmlFor="s_password">Mật khẩu</label>
        <input className={card ? "adm-input" : undefined} type="password" id="s_password" name="password" maxLength={200} autoComplete="new-password" placeholder="Tối thiểu 8 ký tự" {...inv("password")} />
        {err("password")}
      </div>
      <div className="hp" aria-hidden="true" style={{ position: "absolute", left: -9999 }}>
        <label>Để trống<input type="text" name="website_url" tabIndex={-1} autoComplete="off" /></label>
      </div>
      <label className={card ? "auth-agree" : "agree"}>
        <input type="checkbox" name="agree" {...inv("agree")} />
        <span>Tôi đồng ý với Điều khoản sử dụng, <a href="/doi-tac/dieu-khoan" target="_blank">Điều khoản đối tác</a> và Chính sách bảo mật của LeadScan.</span>
      </label>
      {err("agree")}
    </>
  );

  return (
    <>
      <GoogleButton label="Đăng ký bằng Google" next={after} divider="hoặc đăng ký bằng email" />
      <form ref={formRef} noValidate onSubmit={onSubmit} onInput={clearError} onChange={clearError} className={card ? "auth-form" : "auth-form-landing"}>
        {banner ? <div className={card ? "adm-alert" : "form-alert show"} role="alert">{banner}</div> : null}
        {card ? fields : <div className="fgrid">{fields}</div>}
        <button type="submit" className={card ? "adm-btn primary auth-wide" : busy ? "btn btn-primary loading" : "btn btn-primary"} disabled={busy}>
          {card ? null : <span className="spin" aria-hidden="true"></span>}
          <span>{busy ? "Đang tạo tài khoản…" : "Tạo tài khoản"}</span>
        </button>
        <p className={card ? "muted auth-foot" : "auth-foot-landing"}>
          Đã có tài khoản? <a href={loginUrl(next || (role === "doi-tac" ? "/doi-tac/tong-quan" : undefined))}>Đăng nhập</a>
        </p>
      </form>
    </>
  );
}
