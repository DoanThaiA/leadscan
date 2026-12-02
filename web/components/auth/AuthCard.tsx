import Link from "next/link";
import type { ReactNode } from "react";

import { Logo } from "@/components/brand/Logo";

/** Khung thẻ ở giữa màn hình cho các trang tài khoản (đăng nhập, đăng ký, xác thực email…). */
export default function AuthCard({ title, sub, steps, children }: { title: string; sub?: ReactNode; steps?: [string[], number]; children: ReactNode }) {
  return (
    <div className="adm-login">
      <div className="adm-card">
        <Link href="/" className="adm-logo" aria-label="LeadScan – trang chủ"><Logo height={28} /></Link>
        {steps ? (
          <div className="auth-steps" aria-label="Các bước">
            {steps[0].map((s, i) => <span key={s} className={i === steps[1] ? "on" : undefined} aria-current={i === steps[1] ? "step" : undefined}>{i + 1}. {s}</span>)}
          </div>
        ) : null}
        <div style={{ textAlign: "center" }}>
          <h1>{title}</h1>
          {sub ? <p className="muted" style={{ marginTop: 4 }}>{sub}</p> : null}
        </div>
        {children}
      </div>
    </div>
  );
}
