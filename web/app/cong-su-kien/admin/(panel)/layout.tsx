"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { type ReactNode, useEffect, useState } from "react";

import { AdminProvider, useAdmin } from "@/components/admin/AdminContext";
import { NoAccess } from "@/components/admin/Can";
import { Icon, initials } from "@/components/admin/ui";
import { useSite } from "@/components/sites/SiteContext";
import { canOpen } from "@/lib/admin/access";
import { api } from "@/lib/admin/api";

// Cổng quản lý sự kiện và hội viên CLB; riêng EPC có thêm website (nội dung, ghế, đơn gia nhập). Không có khách hàng / thanh toán / bài viết của LeadScan
const NAV: { href: string; label: string; icon: string; sites?: string[] }[] = [
  { href: "/admin", label: "Tổng quan", icon: "chart", sites: ["epc"] },
  { href: "/admin/su-kien", label: "Sự kiện", icon: "ticket" },
  { href: "/admin/su-kien/dang-ky", label: "Đăng ký sự kiện", icon: "users" },
  { href: "/admin/don-gia-nhap", label: "Đơn gia nhập", icon: "note", sites: ["epc"] },
  { href: "/admin/hoi-vien", label: "Hội viên CLB", icon: "user" },
  { href: "/admin/phan-nganh", label: "Chi hội & ghế", icon: "layers", sites: ["epc"] },
  { href: "/admin/hoi-phi", label: "Hội phí", icon: "wallet", sites: ["epc"] },
  { href: "/admin/phien-hop", label: "Phiên họp EPC", icon: "calendar", sites: ["epc"] },
  { href: "/admin/co-hoi", label: "Cơ hội EPC", icon: "note", sites: ["epc"] },
  { href: "/admin/ket-qua", label: "Kết quả", icon: "note", sites: ["epc"] },
  { href: "/admin/bang-diem", label: "Bảng điểm", icon: "chart", sites: ["epc"] },
  { href: "/admin/tai-lieu", label: "Tài liệu và NDA", icon: "lock", sites: ["epc"] },
  { href: "/admin/mua-chung", label: "Mua chung và combo", icon: "wallet", sites: ["epc"] },
  { href: "/admin/dao-tao", label: "Đào tạo và nhóm ngành", icon: "book", sites: ["epc"] },
  { href: "/admin/doi-tac-quoc-te", label: "Đối tác quốc tế", icon: "users", sites: ["epc"] },
  { href: "/admin/bieu-quyet", label: "Biểu quyết và bầu cử", icon: "note", sites: ["epc"] },
  { href: "/admin/khieu-nai", label: "Giải trình và khiếu nại", icon: "note", sites: ["epc"] },
  { href: "/admin/nhan-vien", label: "Phân quyền Chi hội", icon: "users", sites: ["epc"] },
  { href: "/admin/noi-dung", label: "Nội dung website", icon: "edit", sites: ["epc"] },
  { href: "/admin/tai-khoan", label: "Tài khoản của tôi", icon: "key" },
];

function active(path: string): string {
  if (path.startsWith("/admin/su-kien/dang-ky")) return "/admin/su-kien/dang-ky";
  if (path.startsWith("/admin/su-kien")) return "/admin/su-kien";
  for (const { href } of NAV) if (path === href || (href !== "/admin" && path.startsWith(href + "/"))) return href;
  if (path.startsWith("/admin/tai-khoan")) return "/admin/tai-khoan";
  return "";
}

function Shell({ children }: { children: ReactNode }) {
  const site = useSite();
  const { user } = useAdmin();
  const path = usePathname();
  const router = useRouter();
  const [open, setOpen] = useState(false);
  const on = active(path);
  function mayOpen(href: string) {
    if (href === "/admin") return true;
    const route = NAV.find((n) => href === n.href || (n.href !== "/admin" && href.startsWith(n.href + "/")));
    if (route?.sites && !route.sites.includes(site.key)) return false;
    if (route?.href === "/admin/nhan-vien") return user.role === "admin";
    if (route?.href === "/admin/co-hoi") return user.permissions.includes("epc_referrals.view");
    if (route?.href === "/admin/dao-tao") return user.permissions.includes("epc_activities.view");
    return canOpen(user, href);
  }

  useEffect(() => setOpen(false), [path]);

  async function logout() {
    await api.post("/auth/logout").catch(() => {});
    router.replace("/admin/login");
  }

  const logo = (
    <>
      {/* eslint-disable-next-line @next/next/no-img-element */}
      <img src={site.mark} alt="" aria-hidden="true" style={{ height: 30, width: "auto" }} />
      <span style={{ display: "grid", lineHeight: 1.15 }}>
        <b style={{ fontSize: 14, color: "var(--ink)" }}>{site.name}</b>
        <small style={{ margin: 0, width: "fit-content" }}>{site.key === "epc" ? "Quản trị website" : "Quản trị sự kiện"}</small>
      </span>
    </>
  );

  return (
    <div className="adm-shell">
      <div className="adm-mtop">
        <button className="adm-btn ghost sm" aria-label="Mở menu" onClick={() => setOpen(true)}>
          <Icon name="menu" />
        </button>
        <Link href="/admin" aria-label={`Quản trị ${site.name}`} style={{ display: "flex", gap: 8, alignItems: "center" }}>{logo}</Link>
        <span style={{ width: 30 }} />
      </div>
      {open ? <div className="adm-scrim" onClick={() => setOpen(false)} /> : null}

      <aside className={open ? "adm-side open" : "adm-side"}>
        <Link href="/admin" className="adm-logo" style={{ gap: 10 }}>{logo}</Link>
        <nav className="adm-nav" aria-label="Quản trị sự kiện">
          {NAV.filter((n) => (!n.sites || n.sites.includes(site.key)) && mayOpen(n.href)).map((n) => (
            <Link key={n.href} href={n.href} className={on === n.href ? "on" : undefined} aria-current={on === n.href ? "page" : undefined}>
              <Icon name={n.icon} />
              {n.label}
            </Link>
          ))}
        </nav>
        <div className="adm-side-foot">
          <div className="adm-me">
            <span className="adm-avatar">{initials(user.full_name)}</span>
            <div>
              <b>{user.full_name}</b>
              <span>{user.site ? user.role_name : "Quản trị viên LeadScan"}</span>
            </div>
          </div>
          <a className="adm-btn sm" href="/" target="_blank" rel="noopener">
            <Icon name="external" size={14} /> {site.key === "epc" ? "Xem website" : "Xem trang sự kiện"}
          </a>
          <button className="adm-btn sm ghost" onClick={logout}>
            <Icon name="logout" size={14} /> Đăng xuất
          </button>
        </div>
      </aside>

      <main className="adm-main">{mayOpen(path) ? children : <NoAccess />}</main>
    </div>
  );
}

export default function PortalPanelLayout({ children }: { children: ReactNode }) {
  return (
    <AdminProvider fallback={<div className="adm-empty" style={{ paddingTop: 120 }}>Đang tải…</div>}>
      <Shell>{children}</Shell>
    </AdminProvider>
  );
}
