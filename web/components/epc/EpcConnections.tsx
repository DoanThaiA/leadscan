"use client";

import { type FormEvent, useEffect, useState } from "react";
import { errMsg } from "@/lib/api";
import { type EpcProfile, dateLabel, meetingTime, memberApi } from "@/lib/epc-member-client";
import { vnd } from "@/lib/epc";

type Contact = { id: number; company: string; industry: string; chapter_id: number; email: string; phone: string };
type Notice = { title: string; detail: string; time: string; href: string };
type Need = { id: number; account_id: number; chapter_id: number; title: string; kind: keyof typeof needKind; industry: string;
  description: string; closed_at: string | null; company?: string; matched_need?: string };
export type Referral = { id: number; title: string; status: keyof typeof referralStatus; category: string; recipient_id: number; sender_id: number;
  privacy: "club" | "limited" | "secret"; description: string; contact: string; value: number | null; response: string; dispute: string;
  resolution: string; deadline_at: string; overdue: boolean; agreement_id?: number | null; agreement_signed?: boolean };
type One = { id: number; partner: string; proposer: string; partner_id: number; proposer_id: number; starts_at: string; duration: number;
  status: keyof typeof oneStatus; place: string; notes: string };
const needKind = { buy: "Mua", sell: "Bán", cooperate: "Hợp tác" };
export const referralStatus = { new: "Chờ phản hồi", contacted: "Đã liên hệ", negotiating: "Đang đàm phán", successful: "Thành công", declined: "Không phù hợp" };
const oneStatus = { proposed: "Đã đề xuất", confirmed: "Đã xác nhận lịch", completed: "Đã gặp", rejected: "Từ chối", cancelled: "Đã hủy" };
const categories = { sale: "Bán hàng", supplier: "Mua hàng và nhà cung cấp", manufacture: "Gia công", saving: "Tối ưu chi phí",
  finance: "Vốn và tài chính", hiring: "Nhân sự", international: "Quốc tế" };

function useList<T>(route: string | null) {
  const [items, setItems] = useState<T[]>([]);
  const [error, setError] = useState("");
  const [version, setVersion] = useState(0);
  useEffect(() => {
    if (!route) return;
    let active = true;
    memberApi.get<{ items: T[] }>(route).then((r) => { if (active) setItems(r.items); }, (e) => { if (active) setError(errMsg(e)); });
    return () => { active = false; };
  }, [route, version]);
  return { items, error, setError, reload: () => setVersion((x) => x + 1) };
}

function Refs({ detail, profile }: { detail?: string; profile: EpcProfile }) {
  const list = useList<Referral>(detail ? null : "/referrals");
  const [item, setItem] = useState<Referral | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  useEffect(() => {
    if (!detail) return;
    let active = true;
    memberApi.get<Referral>(`/referrals/${detail}`).then((r) => { if (active) setItem(r); }, (e) => { if (active) setError(errMsg(e)); });
    return () => { active = false; };
  }, [detail]);
  async function submit(e: FormEvent<HTMLFormElement>, action: string) {
    e.preventDefault();
    if (!detail) return;
    setBusy(true);
    setError("");
    try { setItem(await memberApi.post<Referral>(`/referrals/${detail}/${action}`, Object.fromEntries(new FormData(e.currentTarget)))); }
    catch (e) { setError(errMsg(e)); }
    finally { setBusy(false); }
  }
  if (!detail) return <>
    {list.error ? <p className="form-alert show" role="alert">{list.error}</p> : null}
    <a className="btn btn-outline" href="/thanh-vien/co-hoi/moi">Trao cơ hội</a>
    {list.items.length ? <ul className="ep-cards">{list.items.map((r) => <li className="ep-card" key={r.id}>
      <h3><a href={`/thanh-vien/co-hoi/${r.id}`}>{r.title}</a></h3>
      <p>{r.sender_id === profile.id ? "Đã trao" : "Đã nhận"} · {referralStatus[r.status]}{r.overdue ? " · Quá hạn" : ""}</p>
      <p>Hạn phản hồi {meetingTime(r.deadline_at)}</p>
    </li>)}</ul> : <p className="ep-note">Chưa có cơ hội đã trao hoặc nhận.</p>}
  </>;
  return <>
    {error ? <p className="form-alert show" role="alert">{error}</p> : null}
    {item ? <>
      <article className="ep-card"><h2>{item.title}</h2><p>{referralStatus[item.status]} · Hạn {meetingTime(item.deadline_at)}</p>
        {item.overdue ? <p>Đã quá hạn phản hồi.</p> : null}
        {item.privacy === "secret" && !item.contact ? <p>Nội dung cấp Mật đang chờ hoàn tất thỏa thuận bảo mật.</p> : null}
        {item.agreement_id && !item.agreement_signed ? <p><a href="/thanh-vien/tai-lieu">Xem và xác nhận cam kết bảo mật</a></p> : null}
        {item.contact ? <p>Đầu mối {item.contact}</p> : null}
        {item.value ? <p>Giá trị ước tính {vnd(item.value)}</p> : null}
        {item.description ? <p style={{ whiteSpace: "pre-wrap" }}>{item.description}</p> : null}
        {item.response ? <p>Phản hồi {item.response}</p> : null}
        {item.dispute ? <p>Phản ánh {item.dispute}</p> : null}
        {item.resolution ? <p>Kết quả xử lý {item.resolution}</p> : null}
      </article>
      {item.recipient_id === profile.id && !["successful", "declined"].includes(item.status) ? (
        <form className="form-card ep-form ep-portal-form" onSubmit={(e) => submit(e, "reply")}>
          <h2>Phản hồi</h2>
          <label className="fld">Trạng thái<select name="status" defaultValue={item.privacy === "secret" && !item.agreement_signed ? "declined" : "contacted"}>
            {Object.entries(referralStatus).filter(([s]) => s !== "new" && (item.privacy !== "secret" || item.agreement_signed || s === "declined"))
              .map(([value, label]) => <option key={value} value={value}>{label}</option>)}
          </select></label>
          <label className="fld">Nội dung<textarea name="response" required minLength={2} maxLength={5000} /></label>
          <button className="btn btn-primary" disabled={busy}>Cập nhật</button>
        </form>
      ) : null}
      {!item.dispute ? <form className="form-card ep-form ep-portal-form" onSubmit={(e) => submit(e, "dispute")}>
        <label className="fld">Phản ánh cho ban thư ký<textarea name="note" required minLength={2} maxLength={3500} /></label>
        <button className="btn btn-outline" disabled={busy}>Gửi phản ánh</button>
      </form> : null}
    </> : !error ? <p>Đang tải cơ hội…</p> : null}
  </>;
}

function ConnectionCreate({ profile, mode }: { profile: EpcProfile; mode: "need" | "referral" | "one" }) {
  const peers = useList<Contact>(mode === "need" ? null : "/contacts");
  const [cid, setCid] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  async function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    setError("");
    setBusy(true);
    const f = Object.fromEntries(new FormData(e.currentTarget));
    try {
      if (mode === "need") {
        await memberApi.post("/needs", { ...f, chapter_id: Number(cid) });
        location.assign("/thanh-vien/nhu-cau");
      } else if (mode === "one") {
        await memberApi.post("/one-to-one", { ...f, chapter_id: Number(cid), partner_id: Number(f.partner_id), duration: Number(f.duration) });
        location.assign("/thanh-vien/gap-1-1");
      } else {
        const ref = await memberApi.post<Referral>("/referrals", {
          ...f, chapter_id: Number(cid), recipient_id: Number(f.recipient_id), value: Number(f.value) || null, consent: f.consent === "on",
        });
        location.assign(`/thanh-vien/co-hoi/${ref.id}`);
      }
    } catch (e) { setError(errMsg(e)); }
    finally { setBusy(false); }
  }
  return <form className="form-card ep-form ep-portal-form" onSubmit={submit}>
    {error || peers.error ? <p className="form-alert show" role="alert">{error || peers.error}</p> : null}
    <label className="fld">Chi hội<select required value={cid} onChange={(e) => setCid(e.target.value)}>
      <option value="">Chọn Chi hội</option>{profile.chapters.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}
    </select></label>
    {mode !== "need" ? <label className="fld">Hội viên<select name={mode === "one" ? "partner_id" : "recipient_id"} required key={cid}>
      <option value="">Chọn hội viên</option>{peers.items.filter((p) => p.chapter_id === Number(cid)).map((p) => <option key={p.id} value={p.id}>{p.company}</option>)}
    </select></label> : null}
    {mode === "need" ? <>
      <label className="fld">Loại nhu cầu<select name="kind">{Object.entries(needKind).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select></label>
      <label className="fld">Tiêu đề<input name="title" required maxLength={180} /></label>
      <label className="fld">Ngành và từ khóa<input name="industry" required maxLength={180} /></label>
      <label className="fld">Nhu cầu có thể chia sẻ trong Chi hội<textarea name="description" required maxLength={5000} rows={4} /></label>
      <label className="fld">Tóm tắt đề nghị công khai (không bắt buộc)
        <textarea name="public_summary" maxLength={600} rows={3} />
        <span className="hint">Bỏ tên, thông tin liên hệ và chi tiết nhận diện. Ban thư ký sẽ duyệt trước khi đăng.</span>
      </label>
    </> : mode === "one" ? <>
      <label className="fld">Ngày giờ Việt Nam<input name="starts_at" type="datetime-local" required /></label>
      <label className="fld">Thời lượng (phút)<input name="duration" type="number" min={30} max={720} defaultValue={30} required /></label>
      <label className="fld">Hình thức<select name="format"><option value="in-person">Trực tiếp</option><option value="online">Trực tuyến</option></select></label>
      <label className="fld">Địa điểm hoặc liên kết<input name="place" required maxLength={350} /></label>
      <label className="fld">Nội dung chính<textarea name="notes" rows={3} maxLength={4000} /></label>
    </> : <>
      <label className="fld">Tiêu đề<input name="title" required maxLength={180} /></label>
      <label className="fld">Loại cơ hội<select name="category">{Object.entries(categories).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select></label>
      <label className="fld">Doanh nghiệp có nhu cầu và người liên hệ<input name="contact" required maxLength={450} /></label>
      <label className="fld">Nhu cầu cụ thể<textarea name="description" required maxLength={5000} rows={4} /></label>
      <label className="fld">Giá trị dự kiến (VNĐ)<input type="number" name="value" min={1} max={1000000000000} /></label>
      <label className="fld">Mức độ<select name="temperature"><option value="hot">Nóng</option><option value="warm">Ấm</option><option value="info">Thông tin</option></select></label>
      <label className="fld">Mức bảo mật<select name="privacy" defaultValue="limited"><option value="club">Công khai CLB</option>
        <option value="limited">Hạn chế</option><option value="secret">Mật</option></select></label>
      <label className="agree"><input required name="consent" type="checkbox" />Đầu mối đã đồng ý cho kết nối.</label>
    </>}
    <button className="btn btn-primary" disabled={busy}>{mode === "need" ? "Đăng nhu cầu" : mode === "one" ? "Gửi đề xuất gặp" : "Trao cơ hội"}</button>
  </form>;
}

function Needs({ matches }: { matches: boolean }) {
  const d = useList<Need>(matches ? "/matches" : "/needs");
  return <>
    {d.error ? <p className="form-alert show" role="alert">{d.error}</p> : null}
    {!matches ? <a className="btn btn-outline" href="/thanh-vien/nhu-cau/moi">Đăng nhu cầu</a> : null}
    {d.items.length ? <ul className="ep-cards">{d.items.map((n) => <li className="ep-card" key={n.id}>
      <h2>{n.title}</h2><p>{needKind[n.kind]} · {n.industry}{n.closed_at ? " · Đã đóng" : ""}</p>
      {n.company ? <p>{n.company} · Phù hợp với {n.matched_need}</p> : null}
      <p style={{ whiteSpace: "pre-wrap" }}>{n.description}</p>
      {matches ? <a href="/thanh-vien/co-hoi/moi">Trao cơ hội</a> : !n.closed_at ? <button className="btn btn-outline" onClick={async () => {
        try { await memberApi.post(`/needs/${n.id}/close`); d.reload(); }
        catch (e) { d.setError(errMsg(e)); }
      }}>Đóng nhu cầu</button> : null}
    </li>)}</ul> : <p className="ep-note">{matches ? "Chưa có nhu cầu phù hợp trong Chi hội." : "Bạn chưa đăng nhu cầu."}</p>}
  </>;
}

function OneToOne({ profile }: { profile: EpcProfile }) {
  const d = useList<One>("/one-to-one");
  async function respond(o: One, action: string) {
    d.setError("");
    try { await memberApi.post(`/one-to-one/${o.id}/respond`, { action }); d.reload(); }
    catch (e) { d.setError(errMsg(e)); }
  }
  return <>
    {d.error ? <p className="form-alert show" role="alert">{d.error}</p> : null}
    <ConnectionCreate profile={profile} mode="one" />
    <ul className="ep-cards">{d.items.map((o) => <li key={o.id} className="ep-card">
      <h3>{o.proposer_id === profile.id ? o.partner : o.proposer}</h3>
      <p>{meetingTime(o.starts_at)} · {o.duration} phút · {oneStatus[o.status]}</p><p>{o.place}</p>
      {o.notes ? <p>{o.notes}</p> : null}
      {profile.id === o.partner_id && o.status === "proposed" ? <>
        <button className="btn btn-outline" onClick={() => respond(o, "confirm")}>Xác nhận lịch</button>
        <button className="btn btn-outline" onClick={() => respond(o, "reject")}>Từ chối</button>
      </> : null}
      {profile.id === o.partner_id && ["proposed", "confirmed"].includes(o.status) &&
        Date.now() >= new Date(o.starts_at).getTime() + o.duration * 60000 ?
        <button className="btn btn-primary" onClick={() => respond(o, "complete")}>Xác nhận đã gặp</button> : null}
      {profile.id === o.proposer_id && ["proposed", "confirmed"].includes(o.status) ?
        <button className="btn btn-outline" onClick={() => respond(o, "cancel")}>Hủy đề xuất</button> : null}
    </li>)}</ul>
  </>;
}

function Contacts({ profile }: { profile: EpcProfile }) {
  const d = useList<Contact>("/contacts");
  const [chapter, setChapter] = useState("");
  const shown = d.items.filter((p) => !chapter || p.chapter_id === Number(chapter));
  return <>
    {d.error ? <p className="form-alert show" role="alert">{d.error}</p> : null}
    <label className="fld">Chi hội<select value={chapter} onChange={(e) => setChapter(e.target.value)}>
      <option value="">Tất cả Chi hội của bạn</option>
      {profile.chapters.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}
    </select></label>
    {shown.length ? <ul className="ep-cards">{shown.map((p) => <li className="ep-card" key={`${p.id}:${p.chapter_id}`}>
      <h2>{p.company}</h2><p>{p.industry}</p>{p.email ? <a href={`mailto:${p.email}`}>{p.email}</a> : null}
      {p.phone ? <a href={`tel:${p.phone}`}>{p.phone}</a> : null}
    </li>)}</ul> : <p className="ep-note">Chưa có hội viên khác trong Chi hội đã chọn.</p>}
  </>;
}

function Notices({ compact = false }: { compact?: boolean }) {
  const d = useList<Notice>("/notifications");
  const shown = compact ? d.items.slice(0, 4) : d.items;
  return <>
    {d.error ? <p className="form-alert show" role="alert">{d.error}</p> : null}
    {compact ? <h2>Việc cần làm</h2> : null}
    {shown.length ? <ul className="ep-cards">{shown.map((n, i) => <li className="ep-card" key={`${n.href}:${i}`}>
      <h3><a href={n.href}>{n.title}</a></h3>
      <p>{n.detail} · {n.time.length === 10 ? dateLabel(n.time) : meetingTime(n.time)}</p>
    </li>)}</ul> : <p className="ep-note">Chưa có thông báo cần xử lý.</p>}
  </>;
}

export function EpcConnectionContent({ path, profile }: { path: string; profile: EpcProfile }) {
  switch (path) {
    case "/thanh-vien": return <Notices compact />;
    case "/thanh-vien/thong-bao": return <Notices />;
    case "/thanh-vien/danh-ba": return <Contacts profile={profile} />;
    case "/thanh-vien/nhu-cau": return <Needs matches={false} />;
    case "/thanh-vien/nhu-cau/moi": return <ConnectionCreate profile={profile} mode="need" />;
    case "/thanh-vien/phu-hop": return <Needs matches />;
    case "/thanh-vien/co-hoi": return <Refs profile={profile} />;
    case "/thanh-vien/co-hoi/moi": return <ConnectionCreate profile={profile} mode="referral" />;
    case "/thanh-vien/gap-1-1": return <OneToOne profile={profile} />;
  }
  const detail = path.match(/^\/thanh-vien\/co-hoi\/(\d+)$/);
  return detail ? <Refs detail={detail[1]} profile={profile} /> : null;
}
