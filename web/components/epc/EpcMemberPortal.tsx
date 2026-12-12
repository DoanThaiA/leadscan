"use client";

import QRCode from "qrcode";
import { type FormEvent, type ReactNode, useEffect, useState } from "react";

import { errMsg } from "@/lib/api";
import { PORTAL_GROUPS, PORTAL_PAGES, portalSection, vnd } from "@/lib/epc";
import { type EpcProfile, dateLabel, memberApi } from "@/lib/epc-member-client";
import { EpcMeetingContent } from "./EpcMeetings";
import { EpcConnectionContent } from "./EpcConnections";
import { EpcResultsContent } from "./EpcResults";
import { EpcProgramContent } from "./EpcPrograms";
import { EpcActivityContent } from "./EpcActivities";
import { EpcGovernanceContent } from "./EpcGovernance";
import "./epc-member.css";

export { dateLabel };
export type EpcFee = {
  id: number; code: string; title: string; amount: number; due_on: string; status: "pending" | "overdue" | "paid" | "cancelled";
  paid_at: string | null; bank_account: string; bank_name: string; bank_reference: string | null; qr: string | null;
};

export const feeStatus = { pending: "Chờ thanh toán", overdue: "Quá hạn", paid: "Đã nhận", cancelled: "Đã hủy" };

function PageHeading({ title, text, eyebrow }: { title: string; text?: string; eyebrow?: string }) {
  return (
    <section className="ep-hero ep-hero-sm"><div className="container">
      {eyebrow ? <p className="ep-eyebrow">{eyebrow}</p> : null}
      <h1 className="h-display">{title}</h1>{text ? <p className="cr-lead">{text}</p> : null}
    </div></section>
  );
}

const Svg = ({ id }: { id: string }) => <svg className="icon" aria-hidden="true"><use href={`#i-${id}`} /></svg>;

const QUICK = [
  { href: "/thanh-vien/phien-hop", icon: "users", title: "Phiên họp", text: "Lịch sinh hoạt, điểm danh và tài liệu phiên" },
  { href: "/thanh-vien/nhu-cau/moi", icon: "chat", title: "Đăng nhu cầu", text: "Mua, bán, hợp tác để Chi hội gợi ý ghép cặp" },
  { href: "/thanh-vien/co-hoi/moi", icon: "spark", title: "Trao cơ hội", text: "Giới thiệu khách hàng cho hội viên khác" },
  { href: "/thanh-vien/bang-diem", icon: "gauge", title: "Bảng điểm", text: "Chuyên cần, cơ hội trao và gặp 1-1 trong kỳ" },
  { href: "/thanh-vien/hoi-phi", icon: "wallet", title: "Hội phí", text: "Khoản thu, hạn nộp và mã QR chuyển khoản" },
  { href: "/thanh-vien/ho-so", icon: "brief", title: "Hồ sơ doanh nghiệp", text: "Giới thiệu và hiển thị trong danh bạ" },
];

const initials = (name: string) => {
  const parts = name.trim().split(/\s+/);
  return ((parts.at(-2)?.[0] ?? "") + (parts.at(-1)?.[0] ?? "")).toUpperCase() || "?";
};

function Welcome({ profile }: { profile: EpcProfile }) {
  return (
    <>
      <div className="ep-welcome">
        <span className="ep-avatar" aria-hidden="true">{initials(profile.full_name)}</span>
        <div>
          <p className="ep-eyebrow">Xin chào</p>
          <h2>{profile.full_name}</h2>
          <p>{profile.company}</p>
          {profile.chapters.length || profile.founding_at ? (
            <div className="ep-chips">
              {profile.chapters.map((c) => <span className="ep-chip" key={c.id}>{c.name}</span>)}
              {profile.founding_at ? <span className="ep-chip gold">Hội viên sáng lập</span> : null}
            </div>
          ) : null}
        </div>
      </div>
      <ul className="ep-quick" aria-label="Thao tác nhanh">
        {QUICK.map((q) => (
          <li key={q.href}><a href={q.href}>
            <span className="ep-quick-i"><Svg id={q.icon} /></span>
            <b>{q.title}</b><small>{q.text}</small>
          </a></li>
        ))}
      </ul>
    </>
  );
}

/** Menu cổng hội viên: cột trái trên máy tính, gập thành nút trên điện thoại */
function PortalNav({ path, onLogout }: { path: string; onLogout?: () => void }) {
  const [open, setOpen] = useState(false);
  const current = portalSection(path);
  return (
    <aside className="ep-pside">
      <button type="button" className="ep-pside-btn" aria-expanded={open} aria-controls="ep-pnav" onClick={() => setOpen(!open)}>
        <Svg id="menu" /><span>Menu cổng hội viên</span><b>{PORTAL_PAGES[current] ?? ""}</b>
      </button>
      <nav id="ep-pnav" className={open ? "ep-pnav open" : "ep-pnav"} aria-label="Cổng hội viên">
        {PORTAL_GROUPS.map((g) => (
          <div key={g.label}>
            <p>{g.label}</p>
            {g.items.map((url) => (
              <a key={url} href={url} aria-current={current === url ? "page" : undefined}>{PORTAL_PAGES[url]}</a>
            ))}
          </div>
        ))}
        {onLogout ? <button type="button" className="ep-pnav-out" onClick={onLogout}>Đăng xuất</button> : null}
      </nav>
    </aside>
  );
}

function Message({ children, ok = false }: { children: ReactNode; ok?: boolean }) {
  return children ? <p className={ok ? "ep-note" : "form-alert show"} role={ok ? "status" : "alert"}>{children}</p> : null;
}

/** ?next= chỉ nhận trang trong cổng hội viên (chống chuyển hướng ra ngoài) */
function safeNext() {
  const next = new URLSearchParams(location.search).get("next") ?? "";
  return /^\/thanh-vien(?:[/?]|$)/.test(next) && !next.includes("\\") ? next : "/thanh-vien";
}

export function EpcAuthPage({ path, title }: { path: string; title: string }) {
  const login = path === "/dang-nhap";
  const forgot = path === "/quen-mat-khau";
  const [token, setToken] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");

  useEffect(() => {
    // Đã đăng nhập mà mở /dang-nhap (vd. bấm "Đăng nhập" trên đầu trang) → vào thẳng cổng hội viên.
    // Dùng fetch thường: memberApi gặp 401 sẽ chuyển về chính trang này.
    if (login) {
      void fetch("/api/epc/member/profile", { credentials: "same-origin", cache: "no-store" }).then((r) => {
        if (r.ok) location.replace(safeNext());
      }, () => {});
      return;
    }
    if (!forgot) {
      // Giữ mã đã đọc: effect có thể chạy lại (React Strict Mode) sau khi mã đã được xoá khỏi địa chỉ
      const ma = new URLSearchParams(location.hash.slice(1)).get("ma") ?? "";
      setToken((old) => old || ma);
      if (location.hash) history.replaceState(history.state, "", location.pathname + location.search);
    }
  }, [login, forgot]);

  async function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    setBusy(true);
    setError("");
    setMessage("");
    const form = new FormData(e.currentTarget);
    try {
      if (login) {
        await memberApi.post("/auth/login", { email: form.get("email"), password: form.get("password") });
      } else if (forgot) {
        await memberApi.post("/auth/forgot", { email: form.get("email") });
        setMessage("Nếu email có tài khoản EPC, bạn sẽ nhận được liên kết qua email.");
        return;
      } else {
        if (form.get("password") !== form.get("confirmation")) {
          setError("Hai mật khẩu chưa khớp.");
          return;
        }
        await memberApi.post(path === "/kich-hoat" ? "/auth/activate" : "/auth/reset", { token, password: form.get("password") });
      }
      location.assign(safeNext());
    } catch (e) {
      setError(errMsg(e));
    } finally {
      setBusy(false);
    }
  }
  const missingLink = !login && !forgot && token === "";
  return (
    <>
      <PageHeading title={title} />
      <section className="ep-sec"><div className="container ep-portal">
        <form className="form-card ep-form ep-portal-form" onSubmit={submit}>
          <Message>{error}</Message><Message ok>{message}</Message>
          {missingLink ? <p className="ep-note">Liên kết thiếu mã. Mở lại liên kết trong email hoặc yêu cầu gửi liên kết mới.</p> : null}
          {login || forgot ? <label className="fld">Email hội viên<input autoComplete="email" required type="email" name="email" maxLength={150} /></label> : null}
          {!forgot && !missingLink ? (
            <>
              <label className="fld">Mật khẩu<input required type="password" name="password" minLength={login ? undefined : 8} maxLength={200}
                autoComplete={login ? "current-password" : "new-password"} /></label>
              {!login ? <label className="fld">Nhập lại mật khẩu<input required type="password" name="confirmation" minLength={8} maxLength={200}
                autoComplete="new-password" /></label> : null}
            </>
          ) : null}
          {!missingLink ? <button className="btn btn-primary" disabled={busy || (!login && !forgot && token === null)}>
            {busy ? "Đang xử lý…" : login ? "Đăng nhập" : forgot ? "Gửi liên kết" : "Lưu mật khẩu"}
          </button> : null}
          <a href={login || missingLink ? "/quen-mat-khau" : "/dang-nhap"}>
            {login ? "Quên mật khẩu" : missingLink ? "Yêu cầu liên kết mới" : "Về trang đăng nhập"}
          </a>
        </form>
      </div></section>
    </>
  );
}

function ProfileEditor({ profile, save, representatives }: {
  profile: EpcProfile; save: (p: EpcProfile) => void; representatives: boolean;
}) {
  const [v, setV] = useState(profile);
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  async function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    setBusy(true);
    setMessage("");
    setError("");
    try {
      const next = await memberApi.put<EpcProfile>("/profile", {
        introduction: v.introduction, public_profile: v.public_profile, representatives: v.representatives,
      });
      save(next);
      setV(next);
      setMessage("Đã lưu hồ sơ.");
    } catch (e) {
      setError(errMsg(e));
    } finally {
      setBusy(false);
    }
  }
  return (
    <form className="form-card ep-form ep-portal-form" onSubmit={submit}>
      <Message>{error}</Message><Message ok>{message}</Message>
      {representatives ? (
        <>
          {v.representatives.map((rep, i) => (
            <fieldset className="fs" key={i}>
              <legend>Đại diện {i + 1}</legend>
              <label className="fld">Họ tên<input required value={rep.name} minLength={2} maxLength={150} onChange={(e) =>
                setV({ ...v, representatives: v.representatives.map((p, j) => i === j ? {...p, name:e.target.value} : p) })} /></label>
              <label className="fld">Chức danh<input value={rep.position} maxLength={120} onChange={(e) =>
                setV({ ...v, representatives: v.representatives.map((p, j) => i === j ? {...p, position:e.target.value} : p) })} /></label>
              <button type="button" className="btn btn-outline" onClick={() => setV({ ...v, representatives: v.representatives.filter((_, j) => j !== i) })}>Bỏ đại diện</button>
            </fieldset>
          ))}
          {v.representatives.length < 2 ? <button type="button" className="btn btn-outline" onClick={() =>
            setV({ ...v, representatives: [...v.representatives, { name: "", position: "" }] })}>Thêm người đại diện</button> : null}
        </>
      ) : (
        <>
          <h2>{v.company}</h2>
          <p>{v.industry}</p>
          <label className="fld">Giới thiệu doanh nghiệp<textarea rows={6} maxLength={3000} value={v.introduction}
            onChange={(e) => setV({ ...v, introduction:e.target.value })} /></label>
          <label className="agree"><input type="checkbox" checked={v.public_profile}
            onChange={(e) => setV({ ...v, public_profile:e.target.checked })} />Cho phép hiện tên, ngành và giới thiệu trong danh bạ công khai</label>
        </>
      )}
      <button className="btn btn-primary" disabled={busy}>{busy ? "Đang lưu…" : "Lưu"}</button>
    </form>
  );
}

function FeeQr({ value }: { value: string }) {
  const [src, setSrc] = useState("");
  useEffect(() => {
    let active = true;
    QRCode.toDataURL(value, { width: 240, margin: 2 }).then((data) => { if (active) setSrc(data); }, () => {});
    return () => { active = false; };
  }, [value]);
  // eslint-disable-next-line @next/next/no-img-element
  return src ? <img width={240} height={240} src={src} alt="Mã VietQR chuyển khoản hội phí EPC" /> : null;
}

function Fees() {
  const [data, setData] = useState<EpcFee[] | null>(null);
  const [error, setError] = useState("");
  useEffect(() => { void memberApi.get<{ items: EpcFee[] }>("/fees").then((r) => setData(r.items), (e) => setError(errMsg(e))); }, []);
  if (error) return <Message>{error}</Message>;
  if (!data) return <p aria-live="polite">Đang tải hội phí…</p>;
  if (!data.length) return <p className="ep-note">Chưa có khoản thu nào cho tài khoản của bạn.</p>;
  return (
    <ul className="ep-cards">
      {data.map((f) => (
        <li className="ep-card ep-fee" key={f.id}>
          <div className="ep-fee-top">
            <h2>{f.title}</h2>
            <span className={`ep-st ${f.status === "paid" ? "open" : f.status === "overdue" ? "bad" : f.status === "pending" ? "held" : ""}`}>{feeStatus[f.status]}</span>
          </div>
          <p className="ep-price">{vnd(f.amount)}</p>
          <p className="ep-sub">Hạn nộp {dateLabel(f.due_on)}</p>
          {f.bank_reference ? <p>Mã giao dịch {f.bank_reference}</p> : null}
          {f.qr ? <details><summary>Thông tin và mã QR chuyển khoản</summary>
            <FeeQr value={f.qr} /><p>{f.bank_name} · {f.bank_account}</p>
            <p>Nội dung chuyển khoản <strong>{f.code}</strong></p>
            <p>Ban thư ký sẽ cập nhật sau khi đối soát giao dịch.</p>
          </details> : null}
        </li>
      ))}
    </ul>
  );
}

function AccountSettings({ profile }: { profile: EpcProfile }) {
  const [error, setError] = useState("");
  const [message, setMessage] = useState("");
  const [busy, setBusy] = useState(false);
  async function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    setError("");
    setMessage("");
    setBusy(true);
    const form = e.currentTarget;
    const data = new FormData(form);
    try {
      await memberApi.post("/password", Object.fromEntries(data));
      form.reset();
      setMessage("Đã đổi mật khẩu.");
    } catch (e) { setError(errMsg(e)); }
    finally { setBusy(false); }
  }
  return <form className="form-card ep-form ep-portal-form" onSubmit={submit}>
    <p>Email đăng nhập <strong>{profile.email}</strong></p>
    <Message>{error}</Message><Message ok>{message}</Message>
    <label className="fld">Mật khẩu hiện tại<input name="current_password" autoComplete="current-password" required type="password" maxLength={200} /></label>
    <label className="fld">Mật khẩu mới<input name="new_password" autoComplete="new-password" required type="password" minLength={8} maxLength={200} /></label>
    <button className="btn btn-primary" disabled={busy}>Đổi mật khẩu</button>
  </form>;
}

export function EpcPortalPage({ path, title }: { path: string; title: string }) {
  const [profile, setProfile] = useState<EpcProfile | null>(null);
  const [error, setError] = useState("");
  useEffect(() => { void memberApi.get<EpcProfile>("/profile").then(setProfile, (e) => setError(errMsg(e))); }, []);
  async function logout() {
    try {
      await memberApi.post("/auth/logout");
      location.assign("/dang-nhap");
    } catch (e) { setError(errMsg(e)); }
  }
  return (
    <>
      <PageHeading eyebrow={path === "/thanh-vien" ? undefined : "Cổng hội viên"} title={title} text={profile?.company} />
      <section className="ep-sec ep-portal-sec"><div className="container ep-portal-grid">
        <PortalNav path={path} onLogout={profile ? logout : undefined} />
        <div className="ep-portal">
        <Message>{error}</Message>
        {!profile && !error ? <p className="ep-loading" aria-live="polite">Đang tải hồ sơ…</p> : null}
        {profile && path === "/thanh-vien" ? <Welcome profile={profile} /> : null}
        {profile && (path === "/thanh-vien/ho-so" || path === "/thanh-vien/nguoi-dai-dien") ? (
          <ProfileEditor profile={profile} save={setProfile} representatives={path.endsWith("/nguoi-dai-dien")} />
        ) : null}
        {profile && path === "/thanh-vien/hoi-phi" ? <Fees /> : null}
        {profile && path === "/thanh-vien/tai-khoan" ? <AccountSettings profile={profile} /> : null}
        {profile ? <EpcMeetingContent path={path} profile={profile} /> : null}
        {profile ? <EpcConnectionContent path={path} profile={profile} /> : null}
        {profile ? <EpcResultsContent path={path} profile={profile} /> : null}
        {profile ? <EpcProgramContent path={path} profile={profile} /> : null}
        {profile ? <EpcActivityContent path={path} /> : null}
        {profile ? <EpcGovernanceContent path={path} profile={profile} /> : null}
        </div>
      </div></section>
    </>
  );
}
