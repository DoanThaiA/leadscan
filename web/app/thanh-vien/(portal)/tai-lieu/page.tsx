"use client";

import Link from "next/link";
import { useEffect, useState } from "react";

import { Skeleton } from "@/components/admin/ui";
import { fmtDateTime } from "@/lib/admin/format";
import { fmtPts } from "@/lib/commerce";
import { errMsg, mapi } from "@/lib/member/api";
import { RESOURCE_KIND } from "@/lib/resources";

interface Row {
  id: number;
  points: number;
  created_at: string;
  url: string;
  resource: { slug: string; title: string; kind: string; status: string };
}

/** Tài liệu trả điểm doanh nghiệp đã mở khoá — mọi tài khoản cùng doanh nghiệp dùng chung. */
export default function UnlockedResourcesPage() {
  const [items, setItems] = useState<Row[] | null>(null);
  const [error, setError] = useState("");

  useEffect(() => {
    document.title = "Tài liệu đã mở khoá · LeadScan B2B";
    mapi.get<{ items: Row[] }>("/resources/unlocked").then((d) => setItems(d.items), (e) => setError(errMsg(e)));
  }, []);

  return (
    <>
      <div className="adm-head">
        <div>
          <h1>Tài liệu đã mở khoá</h1>
          <p>Tài liệu doanh nghiệp đã dùng điểm để mở — xem toàn bộ và tải tệp bất cứ lúc nào</p>
        </div>
        <Link className="adm-btn primary" href="/tai-nguyen">Thư viện tài nguyên</Link>
      </div>
      {error ? <div className="adm-alert" style={{ marginBottom: 16 }}>{error}</div> : null}
      <section className="adm-card">
        {!items ? (
          <div className="bd" style={{ display: "grid", gap: 12 }}>{[1, 2, 3].map((i) => <Skeleton key={i} h={40} />)}</div>
        ) : !items.length ? (
          <div className="adm-empty">Chưa mở khoá tài liệu nào. <Link href="/tai-nguyen?truy-cap=points" style={{ color: "var(--brand-600)" }}>Xem tài liệu chuyên sâu →</Link></div>
        ) : (
          <div className="adm-table-wrap">
            <table className="adm-table">
              <thead><tr><th>Tài liệu</th><th>Định dạng</th><th>Điểm đã trả</th><th>Ngày mở</th></tr></thead>
              <tbody>
                {items.map((u) => (
                  <tr key={u.id}>
                    <td>
                      <a className="name" href={u.url}>{u.resource.title}</a>
                      {u.resource.status !== "published" ? <div className="sub">Đã gỡ khỏi thư viện — doanh nghiệp bạn vẫn xem được</div> : null}
                    </td>
                    <td>{RESOURCE_KIND[u.resource.kind] ?? u.resource.kind}</td>
                    <td style={{ whiteSpace: "nowrap" }}>{fmtPts(u.points)}</td>
                    <td style={{ whiteSpace: "nowrap" }}>{fmtDateTime(u.created_at)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>
    </>
  );
}
