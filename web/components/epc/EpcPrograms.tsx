"use client";

import { type FormEvent, useEffect, useState } from "react";
import { RichText } from "@/components/careers/RichText";
import { errMsg } from "@/lib/api";
import { api } from "@/lib/admin/api";
import { useAdmin } from "@/components/admin/AdminContext";
import { type EpcProfile, dateLabel, memberApi } from "@/lib/epc-member-client";
import { vnd } from "@/lib/epc";

type Quote = { id: number; supplier: string; price: number; offer: string; commission: string; status: "pending" | "approved" | "rejected" };
type Kind = "bulk" | "combo" | "green";
type Program = { id: number; title: string; summary: string; kind: Kind; closes_on: string; industry: string; status: "draft" | "open" | "closed" };
type Solution = { id: number; title: string; industry: string; description: string; commission: string; status: Quote["status"] };
type Detail = Program & { terms: string; disclosure: string; unit: string; quotes: Quote[]; can_quote?: boolean;
  commitment?: { quote_id: number | null; quantity: number; note: string };
  commitments?: { company: string; quantity: number; quote_id: number | null; note: string }[] };
const kindName = { bulk: "Mua chung", combo: "Combo tối ưu chi phí", green: "Vốn xanh" };
const statusName = { draft: "Chuẩn bị báo giá", open: "Đang mở", closed: "Đã đóng", pending: "Chờ duyệt", approved: "Đã duyệt", rejected: "Đã từ chối" };

function useData<T>(read: () => Promise<T>, key: string) {
  const [data, setData] = useState<T | null>(null);
  const [error, setError] = useState("");
  const [message, setMessage] = useState("");
  const [busy, setBusy] = useState(false);
  useEffect(() => {
    let active = true;
    read().then((value) => { if (active) setData(value); }, (e) => { if (active) setError(errMsg(e)); });
    return () => { active = false; };
    // The key uniquely identifies the read request.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [key]);
  async function run(call: () => Promise<unknown>, done: string) {
    setBusy(true);
    setError("");
    setMessage("");
    try { await call(); setData(await read()); setMessage(done); }
    catch (e) { setError(errMsg(e)); }
    finally { setBusy(false); }
  }
  return { data, error, message, busy, run };
}

function Flash({ error, message }: { error: string; message: string }) {
  return <>{error ? <p className="form-alert show" role="alert">{error}</p> : null}{message ? <p className="ep-note" role="status">{message}</p> : null}</>;
}

function QuoteTable({ detail, action }: { detail: Detail; action?: (q: Quote, status: "approved" | "rejected") => void }) {
  if (!detail.quotes.length) return null;
  return <div className="rich-table"><table>
    <thead><tr><th>Nhà cung cấp</th><th>Giá / {detail.unit}</th><th>Điều kiện</th><th>Hoa hồng</th>{action ? <th>Duyệt</th> : null}</tr></thead>
    <tbody>{detail.quotes.map((q) => <tr key={q.id}><td>{q.supplier}</td><td>{vnd(q.price)}</td><td>{q.offer}</td><td>{q.commission}</td>
      {action ? <td>{statusName[q.status]} <button type="button" onClick={() => action(q, "approved")}>Duyệt</button>
        <button type="button" onClick={() => action(q, "rejected")}>Từ chối</button></td> : null}</tr>)}</tbody>
  </table></div>;
}

function QuoteForm({ submit, admin, busy }: { submit: (body: Record<string, unknown>, form: HTMLFormElement) => void; admin?: boolean; busy: boolean }) {
  return <form className={admin ? "adm-form bd" : "form-card ep-form ep-portal-form"} onSubmit={(e) => {
    e.preventDefault();
    const f = Object.fromEntries(new FormData(e.currentTarget));
    submit({ ...f, price: Number(f.price) }, e.currentTarget);
  }}>
    {admin ? <label className="fld">Nhà cung cấp<input name="supplier" required maxLength={180} /></label> : null}
    <label className="fld">Giá theo đơn vị (VNĐ)<input name="price" type="number" min={1} max={1000000000000} required /></label>
    <label className="fld">Điều kiện báo giá<textarea name="offer" required minLength={3} maxLength={4000} rows={3} /></label>
    <label className="fld">Hoa hồng và ưu đãi<input name="commission" required maxLength={500} placeholder="Ghi rõ, kể cả khi bằng 0" /></label>
    <button className={admin ? "adm-btn primary" : "btn btn-primary"} disabled={busy}>Gửi báo giá</button>
  </form>;
}

function Programs() {
  const d = useData(() => memberApi.get<{ items: Program[] }>("/programs"), "programs");
  return <>
    <Flash error={d.error} message="" />
    {d.data?.items.length ? <ul className="ep-cards">{d.data.items.map((p) => <li key={p.id} className="ep-card">
      <h2><a href={`/thanh-vien/mua-chung/${p.id}`}>{p.title}</a></h2>
      <p>{kindName[p.kind]} · {statusName[p.status]} · {dateLabel(p.closes_on)}</p><p>{p.summary}</p>
    </li>)}</ul> : <p className="ep-note">Chưa có chương trình trong Chi hội của bạn.</p>}
  </>;
}

function MemberProgram({ id }: { id: string }) {
  const endpoint = `/programs/${id}`;
  const d = useData(() => memberApi.get<Detail>(endpoint), endpoint);
  const p = d.data;
  function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const f = Object.fromEntries(new FormData(e.currentTarget));
    void d.run(() => memberApi.post(`${endpoint}/commit`, { quote_id: Number(f.quote_id) || null,
      quantity: Number(f.quantity) || 1, note: f.note, accept: f.accept === "on" }), "Đã ghi nhận đăng ký.");
  }
  return <>
    <Flash error={d.error} message={d.message} />
    {p ? <>
      <article className="ep-card"><h2>{p.title}</h2><p>{kindName[p.kind]} · Hạn {dateLabel(p.closes_on)}</p>
        <p>{p.summary}</p><h3>Điều kiện tham gia</h3><RichText text={p.terms} /><h3>Hoa hồng và ưu đãi</h3><RichText text={p.disclosure} />
      </article>
      <QuoteTable detail={p} />
      {p.status === "draft" && p.can_quote ? <QuoteForm busy={d.busy} submit={(body, form) =>
        void d.run(async () => { await memberApi.post(`${endpoint}/quote`, body); form.reset(); }, "Đã gửi báo giá để xét duyệt.")} /> : null}
      {p.status === "open" ? <form className="form-card ep-form ep-portal-form" onSubmit={submit}>
        <h2>{p.kind === "bulk" ? "Đăng ký sản lượng" : "Đăng ký tư vấn"}</h2>
        {p.kind === "bulk" ? <>
          <label className="fld">Báo giá<select name="quote_id" required defaultValue={p.commitment?.quote_id ?? ""}><option value="">Chọn nhà cung cấp</option>
            {p.quotes.map((q) => <option key={q.id} value={q.id}>{q.supplier} · {vnd(q.price)}</option>)}</select></label>
          <label className="fld">Sản lượng ({p.unit})<input type="number" name="quantity" min={1} max={100000000} required defaultValue={p.commitment?.quantity} /></label>
        </> : null}
        <label className="fld">Ghi chú<textarea name="note" maxLength={4000} defaultValue={p.commitment?.note} /></label>
        <label className="agree"><input name="accept" required type="checkbox" />Tôi đã đọc các điều kiện, hoa hồng và ưu đãi được công khai.</label>
        <button className="btn btn-primary" disabled={d.busy}>{p.commitment ? "Cập nhật đăng ký" : "Gửi đăng ký"}</button>
        {p.commitment ? <button type="button" className="btn btn-outline" disabled={d.busy}
          onClick={() => d.run(() => memberApi.post(`${endpoint}/withdraw`), "Đã rút đăng ký.")}>Rút đăng ký</button> : null}
      </form> : null}
    </> : null}
  </>;
}

function Solutions({ profile }: { profile: EpcProfile }) {
  const d = useData(() => memberApi.get<{ items: Solution[] }>("/solutions"), "solutions");
  return <>
    <Flash error={d.error} message={d.message} />
    <form className="form-card ep-form ep-portal-form" onSubmit={(e) => {
      e.preventDefault();
      const form = e.currentTarget;
      const f = Object.fromEntries(new FormData(form));
      void d.run(async () => { await memberApi.post("/solutions", { ...f, chapter_id: Number(f.chapter_id) }); form.reset(); }, "Đã gửi đề xuất.");
    }}>
      <h2>Đề xuất giải pháp của đối tác</h2>
      <label className="fld">Chi hội<select name="chapter_id" required><option value="">Chọn</option>
        {profile.chapters.map((c) => <option value={c.id} key={c.id}>{c.name}</option>)}</select></label>
      <label className="fld">Tên giải pháp<input name="title" required maxLength={180} /></label>
      <label className="fld">Ngành áp dụng<input name="industry" required maxLength={150} /></label>
      <label className="fld">Mô tả và khả năng tối ưu chi phí<textarea name="description" required maxLength={6000} /></label>
      <label className="fld">Hoa hồng và ưu đãi<input name="commission" required maxLength={500} /></label>
      <button className="btn btn-primary" disabled={d.busy}>Gửi đề xuất</button>
    </form>
    <ul className="ep-cards">{d.data?.items.map((s) => <li key={s.id} className="ep-card"><h3>{s.title}</h3><p>{statusName[s.status]}</p></li>)}</ul>
  </>;
}

export function EpcProgramContent({ path, profile }: { path: string; profile: EpcProfile }) {
  if (path === "/thanh-vien/mua-chung") return <Programs />;
  if (path === "/thanh-vien/giai-phap") return <Solutions profile={profile} />;
  const match = path.match(/^\/thanh-vien\/mua-chung\/(\d+)$/);
  return match ? <MemberProgram id={match[1]} /> : null;
}

export function EpcProgramAdmin() {
  const { can } = useAdmin();
  const root = useData(() => api.get<{ items: Program[]; chapters: { id: number; name: string }[]; solutions: Solution[] }>("/epc/programs"), "admin-programs");
  const [chosen, select] = useState(0);
  const [kind, setKind] = useState<Kind>("bulk");
  const edit = can("epc_programs.edit");
  return <>
    <div className="adm-head"><div><h1>Mua chung và combo EPC</h1><p>So sánh báo giá và công bố hoa hồng trước khi mở đăng ký.</p></div></div>
    <Flash error={root.error} message={root.message} />
    {edit ? <form className="adm-card adm-form" onSubmit={(e) => {
      e.preventDefault();
      const form = e.currentTarget, f = Object.fromEntries(new FormData(form));
      void root.run(async () => { await api.post("/epc/programs", { ...f, kind, chapter_id: Number(f.chapter_id) }); form.reset(); }, "Đã tạo đợt.");
    }}>
      <div className="hd full"><h2>Tạo chương trình</h2></div>
      <label className="fld">Chi hội<select name="chapter_id" required className="adm-input"><option value="">Chọn</option>
        {root.data?.chapters.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}</select></label>
      <label className="fld">Loại chương trình<select className="adm-input" value={kind} onChange={(e) => setKind(e.target.value as Kind)}>
        {Object.entries(kindName).map(([k, n]) => <option key={k} value={k}>{n}</option>)}</select></label>
      <label className="fld">Tên chương trình<input required name="title" maxLength={180} className="adm-input" /></label>
      <label className="fld">Ngành áp dụng<input name="industry" maxLength={150} className="adm-input" /></label>
      <label className="fld">Ngày đóng<input name="closes_on" required type="date" className="adm-input" /></label>
      <label className="fld">Đơn vị mua<input name="unit" maxLength={40} required={kind === "bulk"} className="adm-input" /></label>
      <label className="fld full">Tóm tắt công khai<textarea name="summary" required maxLength={3000} className="adm-input" /></label>
      <label className="fld full">Điều kiện tham gia<textarea name="terms" required maxLength={12000} className="adm-input" /></label>
      <label className="fld full">Công bố hoa hồng, chi phí điều phối và ưu đãi<textarea name="disclosure" required maxLength={6000} className="adm-input" /></label>
      <button className="adm-btn primary" disabled={root.busy}>Tạo bản nháp</button>
    </form> : null}
    <div className="adm-card"><div className="hd"><h2>Các chương trình</h2></div><div className="bd">
      {root.data?.items.map((p) => <button className="adm-btn" key={p.id} onClick={() => select(p.id)}>{p.title}</button>)}
    </div></div>
    {chosen ? <AdminProgramDetail key={chosen} id={chosen} edit={edit} /> : null}
    <div className="adm-card"><div className="hd"><h2>Đề xuất giải pháp</h2></div><div className="bd">
      {root.data?.solutions.map((s) => <details key={s.id}>
        <summary>{s.title} · {statusName[s.status]}</summary><p>{s.industry} · {s.description}</p><p>Hoa hồng {s.commission}</p>
        {edit ? (["approved", "rejected"] as const).map((status) => <button key={status} className="adm-btn" disabled={root.busy} onClick={() =>
          root.run(() => api.patch(`/epc/solutions/${s.id}`, { status }), "Đã cập nhật đề xuất.")}>{statusName[status]}</button>) : null}
      </details>)}
    </div></div>
  </>;
}

function AdminProgramDetail({ id, edit }: { id: number; edit: boolean }) {
  const path = `/epc/programs/${id}`;
  const d = useData(() => api.get<Detail>(path), path);
  const p = d.data;
  return <div className="adm-card">
    <Flash error={d.error} message={d.message} />
    {p ? <>
      <div className="hd"><h2>{p.title} · {statusName[p.status]}</h2></div>
      <div className="bd"><RichText text={p.disclosure} />
        <QuoteTable detail={p} action={edit && p.status === "draft" ? (q, status) =>
          void d.run(() => api.patch(`${path}/quotes/${q.id}`, { status }), "Đã cập nhật báo giá.") : undefined} />
        {edit && p.status !== "closed" ? <button className="adm-btn primary" disabled={d.busy} onClick={() => {
          const action = p.status === "draft" ? "open" : "close";
          if (confirm(action === "open" ? "Mở đăng ký chương trình với điều kiện đã công bố?" : "Đóng nhận đăng ký chương trình?"))
            void d.run(() => api.post(`${path}/${action}`), "Đã cập nhật trạng thái.");
        }}>{p.status === "draft" ? "Mở đăng ký" : "Đóng đăng ký"}</button> : null}
        {p.commitments?.length ? <ul>{p.commitments.map((r, i) => <li key={i}>
          {r.company} · {r.quantity} {p.unit} {r.quote_id ? `· ${p.quotes.find((q) => q.id === r.quote_id)?.supplier ?? ""}` : ""} · {r.note}
        </li>)}</ul> : null}
      </div>
      {edit && p.status === "draft" && p.kind === "bulk" ? <QuoteForm admin busy={d.busy} submit={(body, form) =>
        void d.run(async () => { await api.post(`${path}/quotes`, body); form.reset(); }, "Đã thêm báo giá.")} /> : null}
    </> : null}
  </div>;
}
