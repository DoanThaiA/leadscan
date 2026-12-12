"use client";

import { type FormEvent, useEffect, useState } from "react";
import { useAdmin } from "@/components/admin/AdminContext";
import { Dialog, Field } from "@/components/admin/ui";
import { type Referral, referralStatus } from "@/components/epc/EpcConnections";
import { api, errMsg } from "@/lib/admin/api";
import { meetingTime } from "@/lib/epc-member-client";

type PublicNeed = { id: number; title: string; summary: string; approved: boolean };

export default function EpcReferralAdmin() {
  const { can } = useAdmin();
  const [items, setItems] = useState<Referral[]>([]);
  const [publicNeeds, setPublicNeeds] = useState<PublicNeed[]>([]);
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
  useEffect(() => {
    let alive = true;
    api.get<{ items: PublicNeed[] }>("/epc/public-opportunities").then(
      (d) => { if (alive) setPublicNeeds(d.items); }, (e) => { if (alive) setError(errMsg(e)); });
    return () => { alive = false; };
  }, [version]);
  async function publish(item: PublicNeed) {
    if (!item.approved && !confirm("Xác nhận bản tóm tắt đã bỏ thông tin nhận diện và có thể công bố?")) return;
    setBusy(true);
    setError("");
    try {
      await api.patch(`/epc/public-opportunities/${item.id}`, { approved: !item.approved });
      setVersion((n) => n + 1);
    } catch (e) { setError(errMsg(e)); }
    finally { setBusy(false); }
  }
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
    <div className="adm-card">
      <div className="adm-toolbar"><h2>Nhu cầu đề nghị công khai</h2></div>
      <div className="adm-table-wrap"><table className="adm-table"><thead><tr><th>Tiêu đề nội bộ</th><th>Tóm tắt công khai</th><th>Trạng thái</th><th>Thao tác</th></tr></thead>
        <tbody>{publicNeeds.map((item) => <tr key={item.id}><td>{item.title}</td><td>{item.summary}</td>
          <td>{item.approved ? "Đã duyệt" : "Chờ duyệt"}</td>
          <td>{can("epc_referrals.edit") ? <button className="adm-btn sm" disabled={busy} onClick={() => publish(item)}>
            {item.approved ? "Gỡ công bố" : "Duyệt công bố"}</button> : null}</td>
        </tr>)}</tbody></table></div>
      {!publicNeeds.length ? <p className="adm-empty">Chưa có nhu cầu gửi duyệt.</p> : null}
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
