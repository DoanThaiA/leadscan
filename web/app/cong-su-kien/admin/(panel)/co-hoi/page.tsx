"use client";

import { type FormEvent, useEffect, useState } from "react";
import { useAdmin } from "@/components/admin/AdminContext";
import { Dialog, Field } from "@/components/admin/ui";
import { type Referral, referralStatus } from "@/components/epc/EpcConnections";
import { api, errMsg } from "@/lib/admin/api";
import { meetingTime } from "@/lib/epc-member-client";

export default function EpcReferralAdmin() {
  const { can } = useAdmin();
  const [items, setItems] = useState<Referral[]>([]);
  const [overdue, setOverdue] = useState(false);
  const [version, setVersion] = useState(0);
  const [r, setR] = useState<Referral | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  useEffect(() => {
    let alive = true;
    api.get<{ items: Referral[] }>(`/epc/referrals?overdue=${overdue}`).then((d) => { if (alive) setItems(d.items); },
      (e) => { if (alive) setError(errMsg(e)); });
    return () => { alive = false; };
  }, [overdue, version]);
  async function resolve(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    if (!r) return;
    setBusy(true);
    setError("");
    try {
      setR(await api.post<Referral>(`/epc/referrals/${r.id}/resolve`, Object.fromEntries(new FormData(e.currentTarget))));
      setVersion((n) => n + 1);
    } catch (e) { setError(errMsg(e)); }
    finally { setBusy(false); }
  }
  return <>
    <div className="adm-head"><div><h1>Cơ hội kinh doanh EPC</h1><p>Theo dõi phản hồi và xử lý phản ánh trong Chi hội.</p></div></div>
    {!r && error ? <p className="adm-alert" role="alert">{error}</p> : null}
    <div className="adm-card">
      <div className="adm-toolbar"><label><input type="checkbox" checked={overdue} onChange={(e) => setOverdue(e.target.checked)} /> Chỉ cơ hội quá hạn</label></div>
      <div className="adm-table-wrap"><table className="adm-table"><thead><tr><th>Cơ hội</th><th>Trạng thái</th><th>Hạn phản hồi</th><th>Phản ánh</th></tr></thead>
        <tbody>{items.map((item) => <tr key={item.id}>
          <td><button className="adm-btn sm" onClick={() => { setError(""); setR(item); }}>{item.title}</button></td>
          <td>{referralStatus[item.status]}</td><td>{meetingTime(item.deadline_at)}{item.overdue ? " · Quá hạn" : ""}</td>
          <td>{item.resolution ? "Đã xử lý" : item.dispute ? "Chờ xử lý" : ""}</td>
        </tr>)}</tbody></table></div>
      {!items.length ? <p className="adm-empty">Chưa có cơ hội phù hợp.</p> : null}
    </div>
    <Dialog open={!!r} title={r?.title ?? ""} onClose={() => setR(null)} footer={r?.dispute && !r.resolution && can("epc_referrals.edit")
      ? <button className="adm-btn primary" form="epc-dispute" disabled={busy}>Lưu kết quả</button> : null}>
      {r ? <form id="epc-dispute" className="adm-form" onSubmit={resolve}>
        {error ? <p className="adm-alert full" role="alert">{error}</p> : null}
        <p className="full">Hạn phản hồi {meetingTime(r.deadline_at)}</p>
        {r.response ? <p className="full">Phản hồi {r.response}</p> : null}
        {r.dispute ? <p className="full">Phản ánh {r.dispute}</p> : null}
        {r.resolution ? <p className="full">Kết quả xử lý {r.resolution}</p> : null}
        {r.dispute && !r.resolution && can("epc_referrals.edit") ? (
          <Field label="Kết quả xử lý" htmlFor="epc-referral-resolution"><textarea className="adm-input" required minLength={2} maxLength={3500}
            id="epc-referral-resolution" name="note" /></Field>
        ) : null}
      </form> : null}
    </Dialog>
  </>;
}
