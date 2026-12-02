"use client";

import { useEffect, useState } from "react";

import CompanyForm from "@/components/auth/CompanyForm";
import PartnerProfileForm from "@/components/auth/PartnerProfileForm";
import { type AuthMe, type Role, SIGNUP_STEPS, fetchMe, here, loginUrl, logout, safeNext, startUrl, verifyUrl } from "@/lib/account";

function readParams(): { role: Role | null; next: string } {
  const p = new URLSearchParams(location.search);
  const v = p.get("vai-tro");
  return { role: v === "thanh-vien" || v === "doi-tac" ? v : null, next: safeNext(p.get("next")) };
}

/**
 * /bat-dau — tài khoản đã đăng nhập + email đã xác thực chọn vai trò và nhập hồ sơ.
 * Chưa đăng nhập → /dang-nhap; email chưa xác thực → /xac-thuc-email; đã có hồ sơ của vai trò → vào cổng.
 */
export default function Start() {
  const [me, setMe] = useState<AuthMe | null>(null);
  const [role, setRole] = useState<Role | null>(null);
  const [next, setNext] = useState("");

  useEffect(() => {
    const q = readParams();
    setRole(q.role);
    setNext(q.next);
    fetchMe(true).then((m) => {
      if (!m.user) return location.replace(loginUrl(here()));
      if (!m.user.email_verified) return location.replace(verifyUrl(here()));
      // đã có hồ sơ của vai trò đang chọn → vào thẳng cổng (hoặc trang đang định quay lại)
      if (q.role === "thanh-vien" && m.member) return location.replace(q.next || "/thanh-vien");
      if (q.role === "doi-tac" && m.partner) return location.replace(q.next || m.home);
      setMe(m);
    });
  }, []);

  function choose(r: Role | null) {
    setRole(r);
    history.replaceState(null, "", r ? startUrl(r, next) : startUrl(undefined, next));
    window.scrollTo({ top: 0, behavior: "smooth" });
  }

  if (!me?.user)
    return (
      <section className="section register" style={{ paddingTop: 48 }}>
        <div className="container"><p className="muted" role="status">Đang tải…</p></div>
      </section>
    );

  const user = me.user;
  const steps = (
    <div className="auth-steps" style={{ justifyContent: "flex-start", marginBottom: 12 }} aria-label="Các bước">
      {SIGNUP_STEPS.map((s, i) => <span key={s} className={i === 2 ? "on" : undefined}>{i + 1}. {s}</span>)}
    </div>
  );
  const other = (
    <p className="reg-alt">
      Không phải tài khoản của bạn ({user.email})?{" "}
      <button type="button" className="auth-link" style={{ fontSize: "inherit" }} onClick={() => logout().then(() => location.replace("/dang-nhap"))}>
        Đăng nhập tài khoản khác
      </button>
    </p>
  );

  if (role === "thanh-vien")
    return (
      <section className="section register" id="dang-ky" style={{ paddingTop: 48 }}>
        <div className="container reg-grid">
          <div className="reg-side">
            {steps}
            <h2 className="h-display">Hồ sơ <b>doanh nghiệp</b></h2>
            <p>Mỗi tài khoản thành viên gắn với 1 doanh nghiệp. Nhập mã số thuế để tự điền thông tin — khoảng 1 phút.</p>
            <ol className="reg-next">
              <li><b>Nhập thông tin doanh nghiệp</b>Mã số thuế, ngành hàng, quy mô và số điện thoại liên hệ.</li>
              <li><b>Thanh toán phí thành viên</b>Nhận điểm để mua phiếu cơ hội trong cổng thành viên.</li>
              <li><b>Đăng nhu cầu, xem cơ hội</b>Vào “Cơ hội phù hợp” để mô tả khách hàng bạn cần tìm.</li>
            </ol>
            <p className="reg-alt"><button type="button" className="auth-link" style={{ fontSize: "inherit" }} onClick={() => choose(null)}>← Chọn vai trò khác</button></p>
            {other}
          </div>
          <div className="form-card"><CompanyForm email={user.email} fullName={user.full_name} next={next || undefined} /></div>
        </div>
      </section>
    );

  if (role === "doi-tac")
    return (
      <section className="section register" id="dang-ky" style={{ paddingTop: 48 }}>
        <div className="container reg-grid">
          <div className="reg-side">
            {steps}
            <h2 className="h-display">Hồ sơ <b>đối tác</b></h2>
            <p>Biết doanh nghiệp đang cần mua? Đăng lên sàn — LeadScan xác minh, kết nối người mua, bạn nhận ít nhất 1 ly cafe cho mỗi cơ hội đạt và hoa hồng khi phiếu được bán.</p>
            <p className="reg-alt"><button type="button" className="auth-link" style={{ fontSize: "inherit" }} onClick={() => choose(null)}>← Chọn vai trò khác</button></p>
            {other}
          </div>
          <div className="form-card"><PartnerProfileForm fullName={user.full_name} /></div>
        </div>
      </section>
    );

  return (
    <section className="section register" style={{ paddingTop: 48 }}>
      <div className="container" style={{ display: "grid", gap: 18, maxWidth: 880 }}>
        {steps}
        <h2 className="h-display">Bạn dùng LeadScan để <b>làm gì?</b></h2>
        <p className="muted">Chọn 1 vai trò để bắt đầu — sau này có thể thêm vai trò còn lại bằng chính tài khoản này.</p>
        <div className="role-grid">
          <div className={me.member ? "role-card has" : "role-card"}>
            <h3>Doanh nghiệp tìm khách hàng</h3>
            <p>Thành viên: xem và mua phiếu cơ hội — doanh nghiệp đang có nhu cầu mua đúng sản phẩm của bạn.</p>
            <ul><li>Cần mã số thuế doanh nghiệp</li><li>Phí thành viên 89.000đ/năm (quy đổi thành điểm)</li></ul>
            {me.member
              ? <a className="btn btn-outline" href="/thanh-vien">Đã có — vào cổng thành viên</a>
              : <button type="button" className="btn btn-primary" onClick={() => choose("thanh-vien")}>Chọn: thành viên doanh nghiệp</button>}
          </div>
          <div className={me.partner ? "role-card has" : "role-card"}>
            <h3>Đối tác giới thiệu cơ hội</h3>
            <p>Đăng cơ hội B2B bạn biết, nhận thưởng khi cơ hội được xác minh và hoa hồng khi phiếu được bán.</p>
            <ul><li>Cá nhân hoặc tổ chức, miễn phí</li><li>Không hỏi CCCD / tài khoản ngân hàng lúc đăng ký</li></ul>
            {me.partner
              ? <a className="btn btn-outline" href={me.home.startsWith("/doi-tac") ? me.home : "/doi-tac/tong-quan"}>Đã có — vào cổng đối tác</a>
              : <button type="button" className="btn btn-primary" onClick={() => choose("doi-tac")}>Chọn: đối tác</button>}
          </div>
        </div>
        {other}
      </div>
    </section>
  );
}
