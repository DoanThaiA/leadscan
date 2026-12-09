"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";

import { useAdmin } from "@/components/admin/AdminContext";
import { canOpen } from "@/lib/admin/access";

const TABS = [
  ["/admin/tai-nguyen", "Tài liệu"],
  ["/admin/tai-nguyen/cho-duyet", "AI chờ duyệt"],
  ["/admin/tai-nguyen/the", "Thẻ & chủ đề"],
  ["/admin/tai-nguyen/dien-gia", "Diễn giả"],
  ["/admin/tai-nguyen/mo-khoa", "Mở khoá bằng điểm"],
  ["/admin/tai-nguyen/thong-ke", "Thống kê"],
  ["/admin/tai-nguyen/ban-tin", "Bản tin"],
] as const;

/** Thanh chuyển giữa các trang quản trị thư viện tài nguyên */
export default function ResourcesNav() {
  const path = usePathname();
  const { user } = useAdmin();
  return (
    <nav className="adm-tabs" style={{ padding: 0, marginBottom: 16 }} aria-label="Thư viện tài nguyên">
      {TABS.filter(([href]) => canOpen(user, href)).map(([href, label]) => (
        <Link key={href} href={href} className={path === href ? "on" : undefined} aria-current={path === href ? "page" : undefined}>{label}</Link>
      ))}
    </nav>
  );
}
