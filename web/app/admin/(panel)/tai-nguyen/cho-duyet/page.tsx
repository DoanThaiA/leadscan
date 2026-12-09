"use client";

import Link from "next/link";
import { useEffect, useState } from "react";

import ResourcesNav from "@/components/admin/resources/ResourcesNav";
import { Skeleton } from "@/components/admin/ui";
import { api, errMsg, qs } from "@/lib/admin/api";
import { fmtDateTime, fmtNum } from "@/lib/admin/format";
import type { PlaybookItem } from "@/lib/resources-admin";

interface Resp {
  items: PlaybookItem[];
  counts: Record<string, number>;
  statuses: Record<string, string>;
}

const TABS = ["draft", "failed", "approved", "rejected"];

/** Hàng chờ duyệt: các bản AI soạn chưa được người duyệt dùng / bỏ, trên mọi tài liệu */
export default function PlaybookQueuePage() {
  const [status, setStatus] = useState("draft");
  const [d, setD] = useState<Resp | null>(null);
  const [error, setError] = useState("");

  useEffect(() => {
    document.title = "AI chờ duyệt · Thư viện tài nguyên";
    setD(null);
    api.get<Resp>("/resource-playbooks" + qs({ status })).then(setD, (e) => setError(errMsg(e)));
  }, [status]);

  return (
    <>
      <div className="adm-head">
        <div><h1>Thư viện tài nguyên</h1><p>Bản AI soạn từ phụ đề / slide. Mở tài liệu → “Xem bản AI” → nạp vào form, kiểm các chỗ ⚠, sửa rồi Lưu.</p></div>
      </div>
      <ResourcesNav />
      {error ? <div className="adm-alert" style={{ marginBottom: 16 }}>{error}</div> : null}
      <section className="adm-card">
        <div className="adm-tabs">
          {TABS.map((k) => (
            <button key={k} className={status === k ? "on" : undefined} onClick={() => setStatus(k)}>
              {d?.statuses[k] ?? k}{d ? <span>{fmtNum(d.counts[k] ?? 0)}</span> : null}
            </button>
          ))}
        </div>
        {!d ? <div className="bd"><Skeleton h={120} /></div> : !d.items.length ? <div className="adm-empty">Không có bản nào.</div> : (
          <div className="adm-table-wrap">
            <table className="adm-table">
              <thead><tr><th>Tài liệu</th><th>Kiểm nguồn</th><th>Mô hình</th><th>Người bấm</th><th>Lúc</th></tr></thead>
              <tbody>
                {d.items.map((p) => (
                  <tr key={p.id}>
                    <td><Link className="name" href={`/admin/tai-nguyen/${p.resource.id}`}>{p.resource.title}</Link>{p.error ? <div className="sub adm-err">{p.error}</div> : null}</td>
                    <td>{p.status === "failed" ? "—" : p.flags.length ? <span className="rs-ai-flagcount">⚠ {p.flags.length} chỗ cần kiểm</span> : "Khớp nguồn"}</td>
                    <td className="sub">{p.model || "—"}{p.cost_usd ? ` · ${p.cost_usd} USD` : ""}</td>
                    <td>{p.requested_by || "—"}</td>
                    <td style={{ whiteSpace: "nowrap" }}>{fmtDateTime(p.created_at)}</td>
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
