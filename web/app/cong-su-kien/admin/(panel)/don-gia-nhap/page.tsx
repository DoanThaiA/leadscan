"use client";

import { type FormEvent, useCallback, useEffect, useState } from "react";

import { useAdmin } from "@/components/admin/AdminContext";
import { Dialog, Field, Icon, Skeleton } from "@/components/admin/ui";
import { Text } from "@/components/epc/admin/fields";
import { api, errMsg, qs } from "@/lib/admin/api";
import { type EpcSeat, TIERS } from "@/lib/epc";

interface App {
  id: number; code: string; kind: "member" | "guest"; status: string; tier: keyof typeof TIERS | ""; chapter_id: number | null; seat_id: number | null;
  industry: string; founding: boolean; company: string; tax_code: string; website: string; address: string; full_name: string; position: string;
  phone: string; email: string; referrer: string; message: string; public_note: string; admin_note: string; member_id: number | null;
  guest_event_id: number | null; guest_event_title: string;
  waiting_for_seat: boolean; international_partner_id: number | null;
  chapter_name: string; seat_name: string; duplicate_tax: boolean; created_at: string; due_at: string | null; overdue: boolean;
}
interface Resp { items: App[]; total: number; page: number; page_size: number; counts: Record<string, number>; statuses: Record<string, string> }
type Vetted = { id: number; company: string; chapter: string };

const BADGE: Record<string, string> = { new: "s-new", reviewing: "s-contacted", need_info: "s-contacted", approved: "s-active",
  rejected: "s-rejected", withdrawn: "s-suspended", ended: "s-suspended" };
const day = (s: string) => new Date(s).toLocaleDateString("vi-VN", { timeZone: "Asia/Ho_Chi_Minh" });

/** Đơn hội viên và đăng ký dự thử gửi từ website EPC */
export default function EpcApplications() {
  const { can, user } = useAdmin();
  const edit = can("epc_apps.edit");
  const [f, setF] = useState({ kind: "", status: "", page: 1, overdue: false, waitlist: false });
  const [search, setSearch] = useState("");
  const [q, setQ] = useState("");
  const [d, setD] = useState<Resp | null>(null);
  const [error, setError] = useState("");
  const [seats, setSeats] = useState<(EpcSeat & { chapter_name: string })[]>([]);
  const [a, setA] = useState<App | null>(null); // đơn gốc đang mở
  const [v, setV] = useState({ status: "", seat_id: "", partner_id: "", referrer: "", public_note: "", admin_note: "" });
  const [partners, setPartners] = useState<Vetted[]>([]);
  const [msg, setMsg] = useState("");
  const [sent, setSent] = useState(false);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    const t = setTimeout(() => { setQ(search.trim()); setF((x) => ({ ...x, page: 1 })); }, 300);
    return () => clearTimeout(t);
  }, [search]);

  const load = useCallback(() => {
    api.get<Resp>("/epc/applications" + qs({ ...f, overdue: f.overdue ? 1 : "", waitlist: f.waitlist ? 1 : "", q })).then((r) => { setD(r); setError(""); }, (e) => setError(errMsg(e)));
  }, [f, q]);
  useEffect(() => { document.title = "Đơn gia nhập · Quản trị"; load(); }, [load]);

  const canSeats = edit || can("epc_site.view");
  const loadSeats = useCallback(() => {
    if (canSeats) api.get<{ seats: (EpcSeat & { chapter_name: string })[] }>("/epc/setup").then((r) => setSeats(r.seats), () => {});
  }, [canSeats]);
  useEffect(loadSeats, [loadSeats]);

  useEffect(() => {
    if (!edit || a?.tier !== "international" || a.status === "approved") return;
    let active = true;
    api.get<{ items: Vetted[] }>(`/epc/applications/${a.id}/international-partners`).then(
      (r) => { if (active) setPartners(r.items); }, (e) => { if (active) setMsg(errMsg(e)); });
    return () => { active = false; };
  }, [a, edit]);

  function open(x: App) {
    setA(x);
    setPartners([]);
    setMsg("");
    setSent(false);
    setV({ status: x.status, seat_id: x.seat_id ? String(x.seat_id) : "", partner_id: x.international_partner_id ? String(x.international_partner_id) : "",
      referrer: x.referrer, public_note: x.public_note, admin_note: x.admin_note });
  }

  async function save() {
    if (!a) return;
    if (v.status === "approved" && a.status !== "approved") {
      if (a.kind === "member" && !v.referrer.trim()) {
        setMsg("Cần ghi hội viên giới thiệu hoặc đơn vị đề cử trước khi kết nạp.");
        return;
      }
      if (a.kind === "member" && a.tier !== "international" && !v.seat_id) {
        setMsg("Chọn ghế phù hợp trước khi kết nạp hội viên.");
        return;
      }
      if (a.tier === "international" && !v.partner_id) {
        setMsg("Chọn hồ sơ quốc tế đã thẩm định trước khi kết nạp.");
        return;
      }
      if (!confirm(a.kind === "member"
        ? `Xác nhận đã kiểm tra người giới thiệu hoặc đơn vị đề cử và đồng ý kết nạp ${a.company}?`
        : `Duyệt đăng ký dự thử của ${a.company}?`)) return;
    }
    setBusy(true);
    setMsg("");
    try {
      const body: Record<string, unknown> = { public_note: v.public_note, admin_note: v.admin_note };
      if (v.status !== a.status) body.status = v.status;
      if ((Number(v.seat_id) || null) !== a.seat_id) body.seat_id = Number(v.seat_id) || null;
      if ((Number(v.partner_id) || null) !== a.international_partner_id) body.international_partner_id = Number(v.partner_id) || null;
      if (v.referrer !== a.referrer) body.referrer = v.referrer;
      await api.patch(`/epc/applications/${a.id}`, body);
      setA(null);
      load();
      loadSeats();
    } catch (e) {
      setMsg(errMsg(e));
    } finally {
      setBusy(false);
    }
  }

  async function remove() {
    if (!a || !confirm(`Xoá đơn ${a.code}? Không thể hoàn tác.`)) return;
    try {
      await api.del(`/epc/applications/${a.id}`);
      setA(null);
      load();
      loadSeats();
    } catch (e) {
      setMsg(errMsg(e));
    }
  }

  async function activate() {
    if (!a) return;
    setMsg("");
    setSent(false);
    setBusy(true);
    try {
      await api.post(`/epc/applications/${a.id}/activate`);
      setSent(true);
    } catch (e) { setMsg(errMsg(e)); }
    finally { setBusy(false); }
  }

  async function endMembership(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    if (!a || !confirm(`Ghi nhận kết thúc tư cách hội viên của ${a.company} và trả ghế về danh mục?`)) return;
    setBusy(true);
    setMsg("");
    try {
      const data = Object.fromEntries(new FormData(e.currentTarget));
      await api.post(`/epc/applications/${a.id}/end-membership`, data);
      setA(null);
      load();
      loadSeats();
    } catch (e) { setMsg(errMsg(e)); }
    finally { setBusy(false); }
  }

  const all = Object.values(d?.counts ?? {}).reduce((x, y) => x + y, 0);
  const pages = d ? Math.max(1, Math.ceil(d.total / d.page_size)) : 1;
  const choices = a ? seats.filter((s) => s.kind === a.tier && (s.status === "open" || s.id === a.seat_id)) : [];
  const rows: [string, string][] = a ? [
    ["Hạng", a.tier ? TIERS[a.tier] : "Đăng ký dự thử"], ["Phân ngành", a.industry], ["Chi hội", a.chapter_name], ["Suất sáng lập", a.founding ? "Đề nghị xét" : ""],
    ["Phiên dự thử", a.guest_event_title],
    ["Mã số thuế", a.tax_code + (a.duplicate_tax ? " (trùng với đơn khác)" : "")], ["Website", a.website], ["Địa chỉ", a.address],
    ["Người đại diện", [a.full_name, a.position].filter(Boolean).join(", ")], ["Điện thoại", a.phone], ["Email", a.email], ["Giới thiệu bởi", a.referrer], ["Lời nhắn", a.message],
    ["Ngày gửi", day(a.created_at)], ["Chờ ghế", a.waiting_for_seat ? a.seat_name : ""],
    ["Hạn trả lời", a.due_at ? day(a.due_at) + (a.overdue ? " (quá hạn)" : "") : ""],
  ].filter((r): r is [string, string] => Boolean(r[1])) : [];
  const canCancelTrial = a?.kind === "guest" && a.status === "approved" && Boolean(a.guest_event_id);
  const ended = a?.status === "ended";
  const statuses = Object.entries(d?.statuses ?? {}).filter(([key]) => key === "ended" ? ended
    : !canCancelTrial || ["approved", "rejected", "withdrawn"].includes(key));

  return (
    <>
      <div className="adm-head"><div><h1>Đơn gia nhập</h1><p>Đơn hội viên và đăng ký dự thử gửi từ website. Hạn xét đơn hội viên là 30 ngày.</p></div></div>
      {error ? <div className="adm-alert" style={{ marginBottom: 16 }}>{error}</div> : null}
      <div className="adm-card">
        <div className="adm-toolbar">
          <div className="adm-search"><Icon name="search" /><input className="adm-input" aria-label="Tìm đơn" placeholder="Doanh nghiệp, người gửi, SĐT, mã đơn, MST" value={search} onChange={(e) => setSearch(e.target.value)} /></div>
          <select className="adm-input" style={{ width: 200 }} aria-label="Loại đơn" value={f.kind} onChange={(e) => setF({ ...f, kind: e.target.value, overdue: e.target.value === "guest" ? false : f.overdue, page: 1 })}><option value="">Mọi loại đơn</option><option value="member">Đơn hội viên</option><option value="guest">Đăng ký dự thử</option></select>
          <label><input type="checkbox" checked={f.overdue} disabled={f.kind === "guest"} onChange={(e) => setF({ ...f, overdue: e.target.checked, waitlist: false, status: "", page: 1 })} /> Chỉ đơn quá hạn</label>
          <label><input type="checkbox" checked={f.waitlist} onChange={(e) => setF({ ...f, waitlist: e.target.checked, overdue: false,
            kind: e.target.checked ? "member" : "", status: "", page: 1 })} /> Danh sách chờ ghế</label>
        </div>
        <div className="adm-tabs">
          <button className={f.status ? "" : "on"} onClick={() => setF({ ...f, status: "", page: 1 })}>Tất cả <span>{all}</span></button>
          {Object.entries(d?.statuses ?? {}).map(([k, n]) => <button key={k} className={f.status === k ? "on" : ""} onClick={() => setF({ ...f, status: k, page: 1 })}>{n} <span>{d?.counts[k] ?? 0}</span></button>)}
        </div>
        {!d ? (error ? null : <div className="bd"><Skeleton h={200} /></div>) : d.items.length ? (
          <div className="adm-table-wrap"><table className="adm-table">
            <thead><tr><th>Doanh nghiệp</th><th>Người gửi</th><th>Hạng / phân ngành</th><th>Trạng thái</th><th>Ngày gửi</th></tr></thead>
            <tbody>{d.items.map((x) => (
              <tr key={x.id} className="link" onClick={() => open(x)}>
                <td><button className="name ec-link">{x.company}</button><div className="sub">{x.code}{x.duplicate_tax ? " · trùng MST" : ""}</div></td>
                <td>{x.full_name}<div className="sub">{x.phone}</div></td>
                <td>{x.tier ? TIERS[x.tier] : "Dự thử"}<div className="sub">{x.seat_name || x.industry}</div></td>
                <td><span className={`adm-badge ${BADGE[x.status]}`}>{d.statuses[x.status]}</span>{x.overdue ? <div className="sub" style={{ color: "var(--danger)" }}>Quá hạn xét</div> : null}</td>
                <td>{day(x.created_at)}</td>
              </tr>
            ))}</tbody>
          </table></div>
        ) : <div className="adm-empty">Chưa có đơn nào.</div>}
        {pages > 1 ? <div className="adm-pager"><span>Trang {f.page}/{pages}</span><div><button className="adm-btn sm" disabled={f.page <= 1} onClick={() => setF({ ...f, page: f.page - 1 })}>Trước</button><button className="adm-btn sm" disabled={f.page >= pages} onClick={() => setF({ ...f, page: f.page + 1 })}>Sau</button></div></div> : null}
      </div>

      <Dialog open={Boolean(a)} wide title={a ? `${a.company} · ${a.code}` : ""} onClose={() => setA(null)} footer={
        <>
          {a && !ended && a.status !== "approved" && can("epc_apps.delete") ? <button className="adm-btn danger" disabled={busy} onClick={remove}>Xoá đơn</button> : null}
          {a?.status === "approved" && a.kind === "member" && edit ? <button className="adm-btn" disabled={busy} onClick={activate}>Gửi lại thư kích hoạt</button> : null}
          {edit && !ended ? <button className="adm-btn primary" disabled={busy} onClick={save}>{busy ? "Đang lưu…" : "Lưu"}</button> : null}
        </>
      }>
        {a && d ? (
          <>
            {msg ? <div className="adm-alert" role="alert" style={{ marginBottom: 12 }}>{msg}</div> : null}
            {sent ? <div className="adm-alert ok" role="status">Đã đưa thư kích hoạt vào hàng đợi.</div> : null}
            <dl className="hv-dl">{rows.map(([k, x]) => <div key={k}><dt>{k}</dt><dd style={{ whiteSpace: "pre-line" }}>{x}</dd></div>)}</dl>
            <fieldset disabled={!edit || ended} className="adm-form" style={{ border: 0, padding: 0, margin: "18px 0 0" }}>
              <Field label="Trạng thái" htmlFor="a-st"><select id="a-st" className="adm-input" disabled={a.status === "approved" && !canCancelTrial} value={v.status} onChange={(e) => setV({ ...v, status: e.target.value })}>{statuses.map(([k, n]) => <option key={k} value={k}>{n}</option>)}</select></Field>
              {a.kind === "member" && a.tier !== "international" && canSeats ? (
                <Field label="Ghế phân ngành" htmlFor="a-seat"><select id="a-seat" className="adm-input" disabled={a.status === "approved"} value={v.seat_id} onChange={(e) => setV({ ...v, seat_id: e.target.value })}><option value="">Chưa gán ghế</option>{choices.map((s) => <option key={s.id} value={s.id}>{[s.chapter_name, s.vsic, s.name, s.segment].filter(Boolean).join(" · ")}</option>)}</select></Field>
              ) : null}
              {edit && a.tier === "international" && a.status !== "approved" ?
                <Field label="Hồ sơ quốc tế đã thẩm định" htmlFor="a-partner">
                  <select id="a-partner" className="adm-input" value={v.partner_id} onChange={(e) => setV({ ...v, partner_id: e.target.value })}>
                    <option value="">Chọn hồ sơ đã thông qua</option>
                    {partners.map((p) => <option key={p.id} value={p.id}>{p.company} · {p.chapter}</option>)}
                  </select>
                </Field> : null}
              {a.kind === "member" && a.status !== "approved" ? (
                <Text full label="Hội viên giới thiệu hoặc đơn vị đề cử" value={v.referrer} max={200} onChange={(referrer) => setV({ ...v, referrer })} />
              ) : null}
              {a.kind === "member" && a.status !== "approved" ? <p className="ec-hint full">“Đang xét duyệt” và “Cần bổ sung” giữ ghế cho đơn này. “Chưa phù hợp” và “Đã rút đơn” trả lại ghế.</p> : null}
              {canCancelTrial ? <p className="ec-hint full">Có thể huỷ đăng ký trước giờ bắt đầu phiên.</p> : null}
              <Text full label="Ghi chú cho người nộp (hiện khi tra cứu đơn)" rows={3} value={v.public_note} max={2000} onChange={(public_note) => setV({ ...v, public_note })} />
              <Text full label="Ghi chú nội bộ" rows={3} value={v.admin_note} max={4000} onChange={(admin_note) => setV({ ...v, admin_note })} />
            </fieldset>
            {user.role === "admin" && a.kind === "member" && a.status === "approved" ? <details>
              <summary>Ghi nhận kết thúc tư cách hội viên</summary>
              <form className="adm-form" onSubmit={endMembership}>
                <Field label="Số hoặc căn cứ quyết định" htmlFor="a-decision">
                  <input id="a-decision" name="decision_ref" className="adm-input" required minLength={3} maxLength={300} />
                </Field>
                <Field label="Thông báo hiển thị khi tra cứu" htmlFor="a-end-note">
                  <input id="a-end-note" name="public_note" className="adm-input" required minLength={3} maxLength={800} />
                </Field>
                <button className="adm-btn danger" disabled={busy}>Xác nhận kết thúc tư cách hội viên</button>
              </form>
            </details> : null}
          </>
        ) : null}
      </Dialog>
    </>
  );
}
