"use client";

import { useEffect, useState } from "react";

import RegisterForm, { type GoogleSignup } from "@/components/landing/RegisterForm";
import { accountState, logoutAll } from "@/lib/account";

export default function Onboarding() {
  const [info, setInfo] = useState<(GoogleSignup & { picture?: string }) | null>(null);

  useEffect(() => {
    const next = new URLSearchParams(location.search).get("next") ?? "";
    fetch("/api/member/onboarding", { credentials: "same-origin", cache: "no-store" })
      .then(async (r) => {
        if (r.ok) {
          const d = await r.json();
          setInfo({ email: d.email, full_name: d.full_name, picture: d.picture, next: next.startsWith("/") && !next.startsWith("//") ? next : undefined });
          return;
        }
        // Không có phiên Google chờ hoàn tất: đã là thành viên → vào cổng; chưa đăng nhập → trang đăng nhập
        const s = await accountState();
        location.replace(s.status === "member" || s.status === "partner" ? s.home || "/thanh-vien" : "/thanh-vien/dang-nhap?next=/hoan-tat-dang-ky");
      })
      .catch(() => location.replace("/thanh-vien/dang-nhap"));
  }, []);

  async function useOther() {
    await logoutAll();
    location.href = "/thanh-vien/dang-nhap";
  }

  return (
    <section className="section register" id="dang-ky" style={{ paddingTop: 48 }}>
      <div className="container reg-grid">
        <div className="reg-side">
          <span className="pill-tag">Bước cuối</span>
          <h2 className="h-display" style={{ marginTop: 16 }}>Hoàn tất hồ sơ <b>doanh nghiệp</b></h2>
          <p>
            Bạn đã đăng nhập bằng Google{info ? <> với <b>{info.email}</b></> : null}. LeadScan là sàn B2B nên mỗi tài khoản thành viên gắn với 1
            doanh nghiệp — nhập mã số thuế để tự điền thông tin, chỉ mất khoảng 1 phút.
          </p>
          <ol className="reg-next">
            <li><b>Nhập thông tin doanh nghiệp</b>Mã số thuế, ngành hàng, quy mô và số điện thoại liên hệ.</li>
            <li><b>Thanh toán phí thành viên</b>Nhận điểm để mua phiếu cơ hội trong cổng thành viên.</li>
            <li><b>Đăng nhu cầu, xem cơ hội</b>Từ lần sau chỉ cần bấm “Tiếp tục với Google” để đăng nhập.</li>
          </ol>
          <p className="reg-alt">
            Không phải tài khoản của bạn? <button type="button" onClick={useOther} style={{ background: "none", border: 0, padding: 0, color: "var(--blue)", font: "inherit", cursor: "pointer", textDecoration: "underline" }}>Đăng nhập tài khoản khác</button>
          </p>
          <p className="reg-alt">Bạn chỉ muốn giới thiệu cơ hội để nhận thưởng? <a href="/doi-tac#dang-ky">Đăng ký đối tác</a></p>
        </div>
        <div className="form-card">
          {info ? <RegisterForm google={info} /> : <p className="muted" role="status">Đang tải…</p>}
        </div>
      </div>
    </section>
  );
}
