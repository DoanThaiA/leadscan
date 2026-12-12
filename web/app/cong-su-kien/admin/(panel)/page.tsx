"use client";

import Link from "next/link";
import { redirect } from "next/navigation";
import { useEffect, useState } from "react";
import { useAdmin } from "@/components/admin/AdminContext";
import { useSite } from "@/components/sites/SiteContext";
import { api, errMsg } from "@/lib/admin/api";

const metrics = [
  { key: "applications", label: "Đơn chờ xử lý", href: "/admin/don-gia-nhap", perm: "epc_apps.view" },
  { key: "referrals", label: "Cơ hội quá hạn phản hồi", href: "/admin/co-hoi", perm: "epc_referrals.view" },
  { key: "fees", label: "Khoản phí quá hạn hoặc đến hạn trong 7 ngày", href: "/admin/hoi-phi", perm: "epc_fees.view" },
];

function EpcOverview() {
  const { can } = useAdmin();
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
    <div className="adm-head"><h1>Tổng quan Chi hội EPC</h1></div>
    {error ? <p className="adm-alert" role="alert">{error}</p> : null}
    {hasMetrics ? <div className="adm-card"><table className="adm-table">
      <thead><tr><th>Việc cần xử lý</th><th>Số lượng</th></tr></thead>
      <tbody>{visible.map(({ key, label, href }) => <tr key={key}>
        <td><Link href={href}>{label}</Link></td><td>{data?.[key] ?? "—"}</td>
      </tr>)}</tbody>
    </table></div> : <p className="adm-empty">Chọn mục được phân công trong menu để làm việc.</p>}
  </>;
}

export default function PortalAdminHome() {
  const site = useSite();
  if (site.key !== "epc") redirect("/admin/su-kien");
  return <EpcOverview />;
}
