"use client";

import { type FormEvent, useEffect, useState } from "react";

import { useAdmin } from "@/components/admin/AdminContext";
import { Dialog, Field } from "@/components/admin/ui";
import { type EpcFee, dateLabel, feeStatus } from "@/components/epc/EpcMemberPortal";
import { api, errMsg, qs } from "@/lib/admin/api";
import { vnd } from "@/lib/epc";

type Chapter = { id: number; name: string };
type Account = { id: number; company: string; founding_at: string | null; chapter_ids: number[] };
type Fee = EpcFee & { company: string };
type Data = { chapters: Chapter[]; items: Fee[]; accounts: Account[]; founding_count: number; founding_limit: number };

export default function EpcFeeAdmin() {
  const { can } = useAdmin();
  const edit = can("epc_fees.edit");
  const [data, setData] = useState<Data | null>(null);
  const [chapter, setChapter] = useState("");
  const [search, setSearch] = useState("");
  const [q, setQ] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [reloading, setReloading] = useState(0);
  const [activeFee, setActiveFee] = useState<Fee | null>(null);
  const [creating, setCreating] = useState(false);
  const [accountId, setAccountId] = useState("");
  const [newChapter, setNewChapter] = useState("");
  const loadAgain = () => setReloading((n) => n + 1);
  const clear = () => { setError(""); setActiveFee(null); setCreating(false); };
  const selected = data?.accounts.find((a) => a.id === Number(accountId));

  useEffect(() => {
    let alive = true;
    api.get<Data>(`/epc/fees${qs({ chapter_id: chapter, q })}`).then((r) => { if (alive) setData(r); },
      (e) => { if (alive) setError(errMsg(e)); });
    return () => { alive = false; };
  }, [chapter, q, reloading]);

  async function action(work: () => Promise<unknown>) {
    setBusy(true);
    setError("");
    try { await work(); clear(); loadAgain(); }
    catch (e) { setError(errMsg(e)); }
    finally { setBusy(false); }
  }

  function issue(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const f = new FormData(e.currentTarget);
    void action(() => api.post("/epc/fees", {
      account_id: Number(accountId), chapter_id: Number(newChapter), title: f.get("title"),
      amount: Number(f.get("amount")), due_on: f.get("due_on"),
    }));
  }

  function confirmPaid(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    if (!activeFee) return;
    const f = new FormData(e.currentTarget);
    void action(() => api.post(`/epc/fees/${activeFee.id}/reconcile`, {
      amount: Number(f.get("amount")), bank_reference: f.get("bank_reference"),
    }));
  }

  return (
    <>
      <div className="adm-head">
        <div><h1>Hội phí EPC</h1><p>Lập khoản thu theo biểu phí được duyệt và đối soát chuyển khoản.</p></div>
        {edit ? <button className="adm-btn primary" onClick={() => { setAccountId(""); setNewChapter(""); setError(""); setCreating(true); }}>Lập khoản thu</button> : null}
      </div>
      {!activeFee && !creating && error ? <p className="adm-alert" role="alert">{error}</p> : null}
      <div className="adm-card" style={{ marginBottom: 16 }}>
        <div className="hd"><h2>Sổ công nợ</h2></div>
        <div className="bd">
          <label>Chi hội <select aria-label="Chi hội" className="adm-input" value={chapter} onChange={(e) => setChapter(e.target.value)}>
            <option value="">Mọi Chi hội được phân công</option>{data?.chapters.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}
          </select></label>
        </div>
        <div className="adm-table-wrap"><table className="adm-table">
          <thead><tr><th>Khoản thu</th><th>Doanh nghiệp</th><th>Số tiền</th><th>Hạn</th><th>Trạng thái</th><th /></tr></thead>
          <tbody>{data?.items.map((f) => (
            <tr key={f.id}><td>{f.title}<div className="sub">{f.code}</div></td><td>{f.company}</td>
              <td>{vnd(f.amount)}</td><td>{dateLabel(f.due_on)}</td><td>{feeStatus[f.status]}{f.bank_reference ? <div className="sub">{f.bank_reference}</div> : null}</td>
              <td>{edit && (f.status === "pending" || f.status === "overdue") ? (
                <button className="adm-btn sm" onClick={() => { setError(""); setActiveFee(f); }}>Đối soát</button>
              ) : null}</td>
            </tr>
          ))}</tbody>
        </table></div>
        {data && !data.items.length ? <p className="adm-empty">Chưa có khoản thu.</p> : null}
      </div>
      <div className="adm-card">
        <div className="hd"><h2>Hội viên sáng lập {data ? `${data.founding_count}/${data.founding_limit}` : ""}</h2></div>
        <form className="adm-toolbar" onSubmit={(e) => { e.preventDefault(); setQ(search); }}>
          <input className="adm-input" aria-label="Tìm hội viên" placeholder="Tên doanh nghiệp hoặc email" value={search} onChange={(e) => setSearch(e.target.value)} />
          <button className="adm-btn sm">Tìm</button>
        </form>
        <div className="adm-table-wrap"><table className="adm-table"><thead><tr><th>Doanh nghiệp</th><th>Suất sáng lập</th><th /></tr></thead>
          <tbody>{data?.accounts.map((a) => <tr key={a.id}><td>{a.company}</td><td>{a.founding_at ? dateLabel(a.founding_at.slice(0, 10)) : "Chưa cấp"}</td>
            <td>{edit && !a.founding_at ? <button className="adm-btn sm" disabled={busy} onClick={() => {
              if (confirm(`Cấp suất sáng lập cho ${a.company}?`)) void action(() => api.post(`/epc/accounts/${a.id}/founding`));
            }}>Cấp suất</button> : null}</td></tr>)}</tbody></table></div>
      </div>
      <Dialog open={creating} title="Lập khoản thu" onClose={clear} footer={<button form="epc-new-fee" className="adm-btn primary" disabled={busy}>Lưu khoản thu</button>}>
        <form className="adm-form" id="epc-new-fee" onSubmit={issue}>
          {error ? <p className="adm-alert full" role="alert">{error}</p> : null}
          <Field label="Doanh nghiệp" htmlFor="fee-company"><select required id="fee-company" className="adm-input" value={accountId}
            onChange={(e) => { setAccountId(e.target.value); setNewChapter(""); }}>
            <option value="">Chọn hội viên</option>{data?.accounts.map((a) => <option key={a.id} value={a.id}>{a.company}</option>)}
          </select></Field>
          <Field label="Chi hội" htmlFor="fee-ch"><select required id="fee-ch" className="adm-input" value={newChapter} onChange={(e) => setNewChapter(e.target.value)}>
            <option value="">Chọn Chi hội</option>{data?.chapters.filter((c) => selected?.chapter_ids.includes(c.id)).map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}
          </select></Field>
          <Field label="Tên khoản thu" htmlFor="fee-title"><input required id="fee-title" name="title" className="adm-input" maxLength={180} /></Field>
          <Field label="Số tiền (VNĐ)" htmlFor="fee-amount"><input required id="fee-amount" name="amount" className="adm-input" type="number" min={1} max={2_000_000_000} /></Field>
          <Field label="Hạn thanh toán" htmlFor="fee-due"><input required id="fee-due" name="due_on" className="adm-input" type="date" /></Field>
        </form>
      </Dialog>
      <Dialog open={!!activeFee} title={activeFee ? `Đối soát ${activeFee.code}` : ""} onClose={clear} footer={<>
        <button className="adm-btn danger" disabled={busy} onClick={() => {
          if (activeFee && confirm("Hủy khoản thu chưa thanh toán này?")) void action(() => api.post(`/epc/fees/${activeFee.id}/cancel`));
        }}>Hủy khoản thu</button>
        <button className="adm-btn primary" form="epc-reconcile" disabled={busy}>Xác nhận đã nhận</button>
      </>}>
        <form className="adm-form" id="epc-reconcile" onSubmit={confirmPaid}>
          {error ? <p className="adm-alert full" role="alert">{error}</p> : null}
          <p className="full">Khoản cần đối soát {activeFee ? vnd(activeFee.amount) : ""}.</p>
          <Field label="Số tiền thực nhận (VNĐ)" htmlFor="fee-paid"><input required id="fee-paid" name="amount" className="adm-input" type="number" min={1} /></Field>
          <Field label="Mã giao dịch ngân hàng" htmlFor="fee-ref"><input required id="fee-ref" name="bank_reference" className="adm-input" minLength={3} maxLength={120} /></Field>
        </form>
      </Dialog>
    </>
  );
}
