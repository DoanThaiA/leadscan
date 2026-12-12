"use client";

import Link from "next/link";
import { redirect } from "next/navigation";
import { useEffect, useState } from "react";
import { useAdmin } from "@/components/admin/AdminContext";
import { Icon } from "@/components/admin/ui";
import { useSite } from "@/components/sites/SiteContext";
import { api, errMsg } from "@/lib/admin/api";

const metrics = [
  { key: "applications", label: "Đơn chờ xử lý", hint: "Xét đơn trong 30 ngày", href: "/admin/don-gia-nhap", perm: "epc_apps.view", icon: "mail" },
  { key: "referrals", label: "Cơ hội quá hạn phản hồi", hint: "Nhắc người nhận phản hồi", href: "/admin/co-hoi", perm: "epc_referrals.view", icon: "spark" },
  { key: "fees", label: "Khoản phí quá hạn hoặc sắp đến hạn", hint: "Trong 7 ngày tới", href: "/admin/hoi-phi", perm: "epc_fees.view", icon: "wallet" },
];

function EpcOverview() {
  const { can, user } = useAdmin();
  const [data, setData] = useState<Record<string, number> | null>(null);
  const [error, setError] = useState("");
  const visible = metrics.filter((item) => can(item.perm));
  const hasMetrics = visible.length > 0;
  useEffect(() => {
    if (!hasMetrics) return;
    let active = true;
    api.get<Record<string, number>>("/epc/overview").then(
      (d) => { if (active) setData(d); }, (e) => { if (active) setError(errMsg(e)); });
    return () => { active = false; };
  }, [hasMetrics]);
  return <>
    <div className="adm-head"><div><h1>Tổng quan EPC</h1><p className="muted">Chào {user.full_name}, đây là các việc cần xử lý.</p></div></div>
    {error ? <p className="adm-alert" role="alert">{error}</p> : null}
    {hasMetrics ? <div className="ep-ov">{visible.map(({ key, label, hint, href, icon }) => {
      const n = data?.[key];
      return <Link key={key} href={href} className={n ? "warn" : undefined}>
        <span><Icon name={icon} size={16} />{label}</span>
        <b>{n ?? "—"}</b>
        <small>{n ? "Mở danh sách →" : hint}</small>
      </Link>;
    })}</div> : <p className="adm-empty">Chọn mục được phân công trong menu để làm việc.</p>}
  </>;
}

export default function PortalAdminHome() {
  const site = useSite();
  if (site.key !== "epc") redirect("/admin/su-kien");
  return <EpcOverview />;
}
