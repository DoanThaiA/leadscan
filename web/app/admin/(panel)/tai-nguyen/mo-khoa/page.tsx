"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";

import { useAdmin } from "@/components/admin/AdminContext";
import ResourcesNav from "@/components/admin/resources/ResourcesNav";
import { Dialog, Field, Skeleton } from "@/components/admin/ui";
import { api, errMsg, qs } from "@/lib/admin/api";
import { fmtDateTime, fmtNum } from "@/lib/admin/format";
import { fmtPoints } from "@/lib/resources";
import type { UnlockAdmin } from "@/lib/resources-admin";

/** Lượt doanh nghiệp mở khoá tài liệu bằng điểm; hoàn điểm khi tài liệu lỗi / mở nhầm. ?tai-lieu=<id> lọc theo 1 tài liệu. */
export default function ResourceUnlocksPage() {
  const { can } = useAdmin();
  const [rid, setRid] = useState<string | null>(null);
  const [d, setD] = useState<{ items: UnlockAdmin[]; total_points: number } | null>(null);
  const [error, setError] = useState("");
  const [refunding, setRefunding] = useState<UnlockAdmin | null>(null);

  useEffect(() => {
    document.title = "Mở khoá bằng điểm · Thư viện tài nguyên";
    setRid(new URLSearchParams(location.search).get("tai-lieu") ?? "");
  }, []);

  const load = useCallback(() => {
    if (rid === null) return;
    api.get<{ items: UnlockAdmin[]; total_points: number }>("/resource-unlocks" + qs({ resource_id: rid })).then(setD, (e) => setError(errMsg(e)));
  }, [rid]);
  useEffect(load, [load]);

  const only = rid && d?.items[0]?.resource;

  return (
    <>
      <div className="adm-head">
        <div>
          <h1>Thư viện tài nguyên</h1>
          <p>Doanh nghiệp đã dùng điểm mở khoá tài liệu. Mở 1 lần, mọi tài khoản trong doanh nghiệp dùng được.{d ? <> Tổng đang thu: <b>{fmtPoints(d.total_points)}</b>.</> : null}</p>
        </div>
      </div>
      <ResourcesNav />
      {error ? <div className="adm-alert" style={{ marginBottom: 16 }}>{error}</div> : null}
      {only ? (
        <div className="adm-alert ok" style={{ marginBottom: 16 }}>
          Đang xem lượt mở khoá của <b>{only.title}</b>. <button className="adm-btn sm" onClick={() => { setRid(""); window.history.replaceState(null, "", location.pathname); }}>Xem tất cả</button>
        </div>
      ) : null}
      <section className="adm-card">
        {!d ? <div className="bd"><Skeleton h={120} /></div> : !d.items.length ? <div className="adm-empty">Chưa có lượt mở khoá nào.</div> : (
          <div className="adm-table-wrap">
            <table className="adm-table">
              <thead><tr><th>Tài liệu</th><th>Doanh nghiệp</th><th>Điểm</th><th>Mở lúc</th><th>Trạng thái</th><th /></tr></thead>
              <tbody>
                {d.items.map((u) => (
                  <tr key={u.id}>
                    <td><Link className="name" href={`/admin/tai-nguyen/${u.resource.id}`}>{u.resource.title}</Link></td>
                    <td><Link href={`/admin/khach-hang/${u.company.id}`}>{u.company.name}</Link><div className="sub mono">{u.company.code}</div></td>
                    <td style={{ whiteSpace: "nowrap" }}>{fmtNum(u.points)}</td>
                    <td style={{ whiteSpace: "nowrap" }}>{fmtDateTime(u.created_at)}</td>
                    <td>
                      {u.refunded ? <><span className="adm-badge s-rejected">Đã hoàn điểm</span><div className="sub">{fmtDateTime(u.refunded_at)}{u.refund_note ? ` — ${u.refund_note}` : ""}</div></>
                        : <span className="adm-badge s-active">Đang mở</span>}
                    </td>
                    <td style={{ textAlign: "right" }}>
                      {!u.refunded && can("resources.refund") ? <button className="adm-btn sm" onClick={() => setRefunding(u)}>Hoàn điểm</button> : null}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>
      {refunding ? <RefundDialog u={refunding} onClose={() => setRefunding(null)} onDone={() => { setRefunding(null); load(); }} /> : null}
    </>
  );
}

function RefundDialog({ u, onClose, onDone }: { u: UnlockAdmin; onClose: () => void; onDone: () => void }) {
  const [note, setNote] = useState("");
  const [msg, setMsg] = useState("");
  const [busy, setBusy] = useState(false);

  async function refund() {
    setBusy(true);
    setMsg("");
    try {
      await api.post(`/resource-unlocks/${u.id}/refund`, { note });
      onDone();
    } catch (e) {
      setMsg(errMsg(e));
      setBusy(false);
    }
  }

  return (
    <Dialog open title="Hoàn điểm mở khoá" onClose={onClose}
      footer={<><button className="adm-btn" onClick={onClose}>Huỷ</button><button className="adm-btn primary" onClick={refund} disabled={busy || note.trim().length < 3}>{busy ? "Đang hoàn…" : `Hoàn ${fmtPoints(u.points)}`}</button></>}>
      {msg ? <div className="adm-alert">{msg}</div> : null}
      <p style={{ marginTop: 0 }}>
        Cộng lại <b>{fmtPoints(u.points)}</b> vào ví của <b>{u.company.name}</b> và khoá lại tài liệu “{u.resource.title}” với doanh nghiệp này. Doanh nghiệp có thể mở lại sau (trả theo giá lúc đó).
      </p>
      <Field label="Lý do (ghi vào lịch sử ví) *" htmlFor="rf-note">
        <input id="rf-note" className="adm-input" value={note} onChange={(e) => setNote(e.target.value)} maxLength={300} placeholder="VD: tệp tải về bị lỗi" autoFocus />
      </Field>
    </Dialog>
  );
}
