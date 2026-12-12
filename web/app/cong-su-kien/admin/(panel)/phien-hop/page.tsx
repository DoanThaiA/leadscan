"use client";

import QRCode from "qrcode";
import { type FormEvent, useEffect, useState } from "react";

import { useAdmin } from "@/components/admin/AdminContext";
import { Dialog, Field } from "@/components/admin/ui";
import { api, errMsg } from "@/lib/admin/api";
import { type Attendance, type Meeting, type MeetingRequest, dateLabel, meetingTime, requestStatus } from "@/lib/epc-member-client";

type Row = MeetingRequest & { company: string };
type Data = { chapters: { id: number; name: string }[]; items: Meeting[]; requests: Row[]; hosts: { id: number; company: string; chapter_id: number }[] };
type Attendee = { id: number; company: string; name: string; representatives: { name: string }[]; attendance: Attendance | null };
type Roster = { meeting: Meeting; accounts: Attendee[]; guests: { id: number; company: string; name: string; confirmed_at: string | null; checked_in_at: string | null }[] };
const labels = { host: "Đăng cai", seasonal: "Tạm hoãn mùa vụ", special: "Tạm hoãn đặc biệt" };

export default function EpcMeetingAdmin() {
  const { can } = useAdmin();
  const edit = can("epc_meetings.edit");
  const [data, setData] = useState<Data | null>(null);
  const [roster, setRoster] = useState<Roster | null>(null);
  const [target, setTarget] = useState<Row | null>(null);
  const [creating, setCreating] = useState(false);
  const [refresh, setRefresh] = useState(0);
  const [chapter, setChapter] = useState("");
  const [kind, setKind] = useState("regular");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [qr, setQr] = useState("");
  const [slots, setSlots] = useState<Record<number, number>>({});

  useEffect(() => {
    let alive = true;
    api.get<Data>("/epc/meetings").then((r) => { if (alive) setData(r); }, (e) => { if (alive) setError(errMsg(e)); });
    return () => { alive = false; };
  }, [refresh]);
  const key = roster?.meeting.checkin_key ?? "";
  useEffect(() => {
    let active = true;
    if (key) QRCode.toDataURL(`${location.origin}/thanh-vien/diem-danh#ma=${key}`, { width: 300, margin: 3 })
      .then((data) => { if (active) setQr(data); }, () => {});
    return () => { active = false; };
  }, [key]);

  async function action(work: () => Promise<unknown>, done: () => void) {
    setBusy(true);
    setError("");
    try { await work(); done(); }
    catch (e) { setError(errMsg(e)); }
    finally { setBusy(false); }
  }
  const reload = () => setRefresh((n) => n + 1);
  async function openRoster(mid: number) {
    setError("");
    setQr("");
    setSlots({});
    try { setRoster(await api.get<Roster>(`/epc/meetings/${mid}/roster`)); }
    catch (e) { setError(errMsg(e)); }
  }
  function create(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const f = new FormData(e.currentTarget);
    void action(() => api.post("/epc/meetings", {
      chapter_id: Number(chapter), kind, title: f.get("title"), venue: f.get("venue"), starts_at: f.get("starts_at"),
      duration: Number(f.get("duration")) || 120, host_id: Number(f.get("host_id")) || null,
      presentations: f.get("presentations"), agenda: f.get("agenda"),
    }), () => { setCreating(false); reload(); });
  }
  function decide(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    if (!target) return;
    const f = new FormData(e.currentTarget);
    void action(() => api.patch(`/epc/meeting-requests/${target.id}`, Object.fromEntries(f)),
      () => { setTarget(null); reload(); });
  }
  function mark(a: Attendee, phase: "in" | "out") {
    if (!roster) return;
    const mid = roster.meeting.id;
    void action(async () => {
      await api.post(`/epc/meetings/${mid}/attendance`, { account_id: a.id, action: phase, slot: slots[a.id] ?? 0 });
      setRoster(await api.get<Roster>(`/epc/meetings/${mid}/roster`));
    }, () => {});
  }
  return <>
    <div className="adm-head"><div><h1>Phiên họp EPC</h1><p>Lập lịch, điểm danh hội viên và xét yêu cầu sinh hoạt.</p></div>
      {edit ? <button className="adm-btn primary" onClick={() => { setError(""); setCreating(true); }}>Lập phiên</button> : null}</div>
    {error && !roster && !target && !creating ? <p className="adm-alert" role="alert">{error}</p> : null}
    <div className="adm-card" style={{ marginBottom: 16 }}>
      <div className="hd"><h2>Lịch phiên</h2></div>
      <div className="adm-table-wrap"><table className="adm-table"><thead><tr><th>Phiên</th><th>Ngày giờ</th><th>Chi hội</th><th /></tr></thead>
        <tbody>{data?.items.map((m) => <tr key={m.id}><td>{m.title}<div className="sub">{m.status === "cancelled" ? "Đã hủy" : m.venue}</div></td>
          <td>{meetingTime(m.starts_at)}</td><td>{data.chapters.find((c) => c.id === m.chapter_id)?.name}</td>
          <td><button className="adm-btn sm" onClick={() => openRoster(m.id)}>Danh sách dự</button>
            {edit && m.status === "published" && Date.now() < new Date(m.starts_at).getTime() ? (
              <button className="adm-btn sm danger" disabled={busy} onClick={() => {
                if (confirm(`Hủy phiên ${m.title}?`)) void action(() => api.post(`/epc/meetings/${m.id}/cancel`), reload);
              }}>Hủy phiên</button>
            ) : null}</td>
        </tr>)}</tbody>
      </table></div>
    </div>
    <div className="adm-card" id="yeu-cau">
      <div className="hd"><h2>Yêu cầu đăng cai và tạm hoãn</h2></div>
      <div className="adm-table-wrap"><table className="adm-table"><thead><tr><th>Doanh nghiệp</th><th>Yêu cầu</th><th>Ngày</th><th>Trạng thái</th><th /></tr></thead>
        <tbody>{data?.requests.map((r) => <tr key={r.id}><td>{r.company}</td><td>{labels[r.kind]}</td><td>{dateLabel(r.starts_on)}</td><td>{requestStatus[r.status]}</td>
          <td><button className="adm-btn sm" onClick={() => { setError(""); setTarget(r); }}>Mở yêu cầu</button></td></tr>)}</tbody>
      </table></div>
    </div>
    <Dialog open={creating} wide title="Lập phiên sinh hoạt" onClose={() => setCreating(false)}
      footer={<button form="epc-new-meeting" className="adm-btn primary" disabled={busy}>Công bố lịch</button>}>
      <form id="epc-new-meeting" className="adm-form" onSubmit={create}>
        {error ? <p className="adm-alert full" role="alert">{error}</p> : null}
        <Field label="Chi hội" htmlFor="mtg-chapter"><select id="mtg-chapter" required className="adm-input" value={chapter} onChange={(e) => setChapter(e.target.value)}>
          <option value="">Chọn Chi hội</option>{data?.chapters.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}
        </select></Field>
        <Field label="Loại phiên" htmlFor="mtg-kind"><select id="mtg-kind" className="adm-input" value={kind} onChange={(e) => setKind(e.target.value)}>
          <option value="regular">Định kỳ (120 phút)</option><option value="factory">Tại nhà máy (150 phút)</option><option value="other">Phiên chuyên đề</option>
        </select></Field>
        <Field label="Tiêu đề" htmlFor="mtg-title"><input id="mtg-title" required name="title" maxLength={180} className="adm-input" /></Field>
        <Field label="Bắt đầu theo giờ Việt Nam" htmlFor="mtg-start"><input id="mtg-start" required type="datetime-local" name="starts_at" className="adm-input" /></Field>
        {kind === "other" ? <Field label="Thời lượng (phút)" htmlFor="mtg-duration"><input id="mtg-duration" type="number" min={30} max={480} defaultValue={120} name="duration" className="adm-input" /></Field> : null}
        <Field label="Địa điểm" htmlFor="mtg-venue"><input id="mtg-venue" required name="venue" maxLength={255} className="adm-input" /></Field>
        {kind === "factory" ? (
          <Field label="Hội viên đăng cai" htmlFor="mtg-host"><select required id="mtg-host" name="host_id" className="adm-input">
            <option value="">Chọn nhà máy</option>{data?.hosts.filter((h) => h.chapter_id === Number(chapter))
              .map((a) => <option key={a.id} value={a.id}>{a.company}</option>)}
          </select></Field>
        ) : null}
        <Field label="Lịch trình bày luân phiên" htmlFor="mtg-presents"><input id="mtg-presents" name="presentations" maxLength={500} className="adm-input" /></Field>
        <Field label="Chương trình" htmlFor="mtg-agenda"><textarea id="mtg-agenda" name="agenda" maxLength={12000} rows={4} className="adm-input" /></Field>
      </form>
    </Dialog>
    <Dialog open={!!target} title={target ? `${labels[target.kind]} · ${target.company}` : ""} onClose={() => setTarget(null)} footer={
      target?.status === "pending" && edit ? <button form="epc-decide" className="adm-btn primary" disabled={busy}>Lưu quyết định</button> : null
    }>
      {target ? <form id="epc-decide" className="adm-form" onSubmit={decide}>
        {error ? <p className="adm-alert full" role="alert">{error}</p> : null}
        <p className="full">{dateLabel(target.starts_on)} đến {dateLabel(target.ends_on)}</p>
        <p className="full" style={{ whiteSpace: "pre-wrap" }}>{target.description}</p>
        {target.status === "pending" && edit ? <>
          <Field label="Kết quả" htmlFor="mtg-decision"><select id="mtg-decision" name="status" className="adm-input"><option value="approved">Duyệt</option><option value="rejected">Từ chối</option></select></Field>
          <Field label="Phản hồi" htmlFor="mtg-reply"><input id="mtg-reply" name="decision" maxLength={600} className="adm-input" /></Field>
        </> : <p className="full">{requestStatus[target.status]} {target.decision}</p>}
      </form> : null}
    </Dialog>
    <Dialog open={!!roster} wide title={roster?.meeting.title ?? ""} onClose={() => setRoster(null)}>
      {error ? <p className="adm-alert" role="alert">{error}</p> : null}
      {qr && key ? <>
        {/* eslint-disable-next-line @next/next/no-img-element */}
        <img src={qr} width={250} height={250} alt="Mã QR điểm danh phiên EPC" />
        <p>Mở mã tại phiên cho hội viên quét lúc đến và lúc ra về.</p>
      </> : null}
      {roster ? <>
        <h3>Hội viên của Chi hội</h3>
        <ul>{roster.accounts.map((a) => <li key={a.id} style={{ marginBlock: 8 }}>
          <strong>{a.company}</strong> · {a.attendance?.attendee ?? a.name}
          {a.attendance?.checked_in_at ? ` · Vào ${meetingTime(a.attendance.checked_in_at)}` : ""}
          {a.attendance?.checked_out_at ? ` · Ra ${meetingTime(a.attendance.checked_out_at)}` : ""}
          {edit && roster.meeting.status === "published" && !a.attendance?.checked_out_at ? <>
            {!a.attendance ? <select className="adm-input" aria-label={`Người dự của ${a.company}`} value={slots[a.id] ?? 0}
              onChange={(e) => setSlots({ ...slots, [a.id]: Number(e.target.value) })}>
              <option value={0}>{a.name}</option>{a.representatives.map((p, i) => <option key={i} value={i + 1}>{p.name}</option>)}
            </select> : null}
            <button className="adm-btn sm" disabled={busy} onClick={() => mark(a, a.attendance?.checked_in_at ? "out" : "in")}>
              {a.attendance?.checked_in_at ? "Ghi nhận ra" : "Điểm danh vào"}
            </button>
          </> : null}
        </li>)}</ul>
        <h3>Khách mời</h3>
        <ul>{roster.guests.map((g) => <li key={g.id} style={{ marginBlock: 8 }}>
          {g.name} · {g.company} · {g.checked_in_at ? "Đã dự" : g.confirmed_at ? "Đã xác nhận" : "Chờ xác nhận"}
          {edit && !g.checked_in_at && roster.meeting.status === "published" ? <button className="adm-btn sm" disabled={busy} onClick={() => {
            const mid = roster.meeting.id;
            void action(async () => {
              await api.post(`/epc/meetings/${mid}/guests/${g.id}/checkin`);
              setRoster(await api.get<Roster>(`/epc/meetings/${mid}/roster`));
            }, () => {});
          }}>Điểm danh khách</button> : null}
        </li>)}</ul>
      </> : null}
    </Dialog>
  </>;
}
