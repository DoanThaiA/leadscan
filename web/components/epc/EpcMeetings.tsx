"use client";

import { type FormEvent, useEffect, useState } from "react";

import { RichText } from "@/components/careers/RichText";
import { createApi, errMsg } from "@/lib/api";
import { type EpcProfile, type Meeting, type MeetingRequest, dateLabel, meetingTime, memberApi, requestStatus } from "@/lib/epc-member-client";

const publicApi = createApi("/api/epc", "/dang-nhap");

function Flash({ error, result }: { error: string; result?: string }) {
  return <>{error ? <p className="form-alert show" role="alert">{error}</p> : null}
    {result ? <p className="ep-note" role="status">{result}</p> : null}</>;
}

function useMeetingData<T>(path: string, initial: T) {
  const [d, setData] = useState(initial);
  const [error, setError] = useState("");
  const [refresh, setRefresh] = useState(0);
  useEffect(() => {
    let live = true;
    memberApi.get<T>(path).then((value) => { if (live) setData(value); }, (e) => { if (live) setError(errMsg(e)); });
    return () => { live = false; };
  }, [path, refresh]);
  return { d, setData, error, setError, reload: () => setRefresh((n) => n + 1) };
}

function MeetingList() {
  const { d, error } = useMeetingData<{ items: Meeting[] } | null>("/meetings", null);
  return <>
    <Flash error={error} />
    {d?.items.length ? <ul className="ep-cards">{d.items.map((m) => <li key={m.id} className="ep-card">
      <h2><a href={`/thanh-vien/phien-hop/${m.id}`}>{m.title}</a></h2>
      <p>{meetingTime(m.starts_at)} · {m.venue}</p><p>{m.status === "cancelled" ? "Đã hủy"
        : m.attendance?.checked_in_at ? "Đã điểm danh" : m.attendance ? `Người dự ${m.attendance.attendee}` : ""}</p>
    </li>)}</ul> : !error ? <p className="ep-note">{d ? "Chi hội chưa có phiên sinh hoạt." : "Đang tải lịch phiên…"}</p> : null}
  </>;
}

function MeetingDetail({ id, profile }: { id: number; profile: EpcProfile }) {
  const { d: m, error, setError, reload } = useMeetingData<Meeting | null>(`/meetings/${id}`, null);
  const [slot, setSlot] = useState("0");
  const [message, setMessage] = useState("");
  const [invitation, setInvitation] = useState("");
  const [busy, setBusy] = useState(false);
  async function action(e: FormEvent<HTMLFormElement>, invite: boolean) {
    e.preventDefault();
    setError("");
    setMessage("");
    setInvitation("");
    setBusy(true);
    const data = Object.fromEntries(new FormData(e.currentTarget));
    try {
      if (invite) {
        const r = await memberApi.post<{ path: string }>(`/meetings/${id}/guests`, data);
        setInvitation(new URL(r.path, location.origin).href);
      } else {
        await memberApi.put(`/meetings/${id}/attendance`, { slot: Number(slot), temporary_name: data.temporary_name ?? "" });
        setMessage("Đã lưu người dự.");
        reload();
      }
    } catch (e) { setError(errMsg(e)); }
    finally { setBusy(false); }
  }
  if (!m) return <Flash error={error} result={!error ? "Đang tải phiên…" : ""} />;
  const accepts = m.status === "published" && Date.now() < new Date(m.starts_at).getTime();
  return <>
    <Flash error={error} result={message} />
    <article className="ep-card">
      <h2>{m.title}</h2><p>{meetingTime(m.starts_at)} · {m.venue}</p>
      {m.status === "cancelled" ? <p>Phiên đã hủy.</p> : null}
      {m.presentations ? <p>Lịch trình bày {m.presentations}</p> : null}
      {m.agenda ? <RichText text={m.agenda} /> : null}
      {m.attendance ? <p>Người tham dự {m.attendance.attendee}{m.attendance.checked_in_at ? ` · Vào lúc ${meetingTime(m.attendance.checked_in_at)}` : ""}</p> : null}
    </article>
    {accepts ? <>
      <form className="form-card ep-form ep-portal-form" onSubmit={(e) => action(e, false)}>
        <h2>Đăng ký người dự</h2>
        <label className="fld">Người tham dự<select value={slot} onChange={(e) => setSlot(e.target.value)}>
          <option value="0">{profile.full_name}</option>
          {profile.representatives.map((p, i) => <option key={i} value={i + 1}>{p.name} · đại diện cố định</option>)}
          <option value="3">Người thay thế tạm thời</option>
        </select></label>
        {slot === "3" ? <label className="fld">Tên người thay thế<input name="temporary_name" required minLength={2} maxLength={150} /></label> : null}
        <button className="btn btn-primary" disabled={busy}>Lưu người dự</button>
      </form>
      <form className="form-card ep-form ep-portal-form" onSubmit={(e) => action(e, true)}>
        <h2>Mời khách dự phiên</h2>
        <label className="fld">Họ tên khách<input name="name" required maxLength={150} /></label>
        <label className="fld">Doanh nghiệp<input name="company" required maxLength={255} /></label>
        <label className="fld">Phân ngành<input name="industry" required maxLength={180} /></label>
        <label className="fld">Email khách<input name="email" type="email" required maxLength={150} /></label>
        <button className="btn btn-outline" disabled={busy}>Tạo liên kết mời</button>
        {invitation ? <label className="fld">Sao chép liên kết để gửi khách<input readOnly value={invitation} onFocus={(e) => e.target.select()} /></label> : null}
      </form>
    </> : null}
  </>;
}

function MeetingRequests({ host, profile }: { host: boolean; profile: EpcProfile }) {
  const { d, error, setError, reload } = useMeetingData<{ items: MeetingRequest[] }>("/meeting-requests", { items: [] });
  const [busy, setBusy] = useState(false);
  async function send(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const form = e.currentTarget;
    const f = new FormData(form);
    setError("");
    setBusy(true);
    try {
      await memberApi.post("/meeting-requests", {
        chapter_id: Number(f.get("chapter_id")), kind: host ? "host" : f.get("kind"), starts_on: f.get("starts_on"),
        ends_on: host ? f.get("starts_on") : f.get("ends_on"), description: f.get("description"),
      });
      form.reset();
      reload();
    } catch (e) { setError(errMsg(e)); }
    finally { setBusy(false); }
  }
  return <>
    <Flash error={error} />
    <form className="form-card ep-form ep-portal-form" onSubmit={send}>
      <h2>{host ? "Đăng ký phiên tại nhà máy" : "Gửi đơn tạm hoãn"}</h2>
      <label className="fld">Chi hội<select required name="chapter_id">
        <option value="">Chọn Chi hội</option>{profile.chapters.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}
      </select></label>
      {!host ? <label className="fld">Lý do tạm hoãn<select name="kind">
        <option value="seasonal">Mùa vụ</option><option value="special">Sức khỏe hoặc lý do đặc biệt</option>
      </select></label> : null}
      <label className="fld">{host ? "Ngày đề xuất" : "Từ ngày"}<input name="starts_on" type="date" required /></label>
      {!host ? <label className="fld">Đến hết ngày<input name="ends_on" type="date" required /></label> : null}
      <label className="fld">{host ? "Thông tin nhà máy và bài toán chi phí" : "Nội dung xin tạm hoãn"}
        <textarea rows={4} name="description" required maxLength={4000} /></label>
      <button className="btn btn-primary" disabled={busy}>Gửi yêu cầu</button>
    </form>
    <ul className="ep-cards">{d.items.filter((r) => host === (r.kind === "host")).map((r) =>
      <li className="ep-card" key={r.id}>
        <h3>{requestStatus[r.status]}</h3><p>{dateLabel(r.starts_on)}{r.ends_on !== r.starts_on ? ` đến ${dateLabel(r.ends_on)}` : ""}</p>
        <p>{r.description}</p>{r.decision ? <p>{r.decision}</p> : null}
      </li>
    )}</ul>
  </>;
}

function GuestList() {
  type Guest = { id: number; company: string; name: string; meeting: string; confirmed_at: string | null; checked_in_at: string | null; path: string };
  const { d, error } = useMeetingData<{ items: Guest[] }>("/meeting-guests", { items: [] });
  return <>
    <Flash error={error} />
    <a className="btn btn-outline" href="/thanh-vien/phien-hop">Chọn phiên để mời khách</a>
    {d.items.length ? <ul className="ep-cards">{d.items.map((g) => <li className="ep-card" key={g.id}>
      <h3>{g.company}</h3><p>{g.name} · {g.meeting}</p><p>{g.checked_in_at ? "Đã dự" : g.confirmed_at ? "Đã xác nhận" : "Chờ xác nhận"}</p>
      <a href={g.path}>Mở liên kết mời</a>
    </li>)}</ul> : <p className="ep-note">Chưa có khách mời.</p>}
  </>;
}

export function EpcMeetingContent({ path, profile }: { path: string; profile: EpcProfile }) {
  if (path === "/thanh-vien/phien-hop") return <MeetingList />;
  if (path === "/thanh-vien/khach-moi") return <GuestList />;
  if (path === "/thanh-vien/dang-cai" || path === "/thanh-vien/tam-hoan") return <MeetingRequests host={path.endsWith("/dang-cai")} profile={profile} />;
  const detail = path.match(/^\/thanh-vien\/phien-hop\/(\d+)$/);
  return detail ? <MeetingDetail id={Number(detail[1])} profile={profile} /> : null;
}

export function EpcMeetingAction({ guest }: { guest?: boolean }) {
  const [token, setToken] = useState("");
  const [error, setError] = useState("");
  const [message, setMessage] = useState("");
  const [busy, setBusy] = useState(false);
  useEffect(() => {
    const ma = new URLSearchParams(location.hash.slice(1)).get("ma") || (!guest ? sessionStorage.getItem("epc-checkin-key") : null);
    if (ma) {
      setToken(ma);
      if (!guest) sessionStorage.setItem("epc-checkin-key", ma);
    }
  }, [guest]);
  async function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    setBusy(true);
    setError("");
    setMessage("");
    const f = new FormData(e.currentTarget);
    try {
      if (guest) {
        const r = await publicApi.post<{ title: string; venue: string; starts_at: string }>("/meeting-invitation/confirm", { token, email: f.get("email") });
        setMessage(`Đã xác nhận dự ${r.title} · ${meetingTime(r.starts_at)} · ${r.venue}.`);
      } else {
        const r = await memberApi.post<{ meeting: string }>("/checkin", { token, action: f.get("action") });
        setMessage(`Đã ghi nhận điểm danh phiên ${r.meeting}.`);
      }
    } catch (e) {
      setError(errMsg(e));
    } finally {
      setBusy(false);
    }
  }
  return <section className="ep-sec"><div className="container ep-portal">
    <h1 className="h-display">{guest ? "Xác nhận lời mời EPC" : "Điểm danh phiên EPC"}</h1>
    <form className="form-card ep-form ep-portal-form" onSubmit={submit}>
      <Flash error={error} result={message} />
      {!token ? <p className="ep-note">Hãy mở liên kết từ thư mời hoặc quét mã trên màn hình tại phiên.</p> : null}
      {guest ? <label className="fld">Email trong lời mời<input name="email" type="email" required maxLength={150} /></label> : <>
        <label className="fld">Thao tác<select name="action"><option value="in">Điểm danh vào</option><option value="out">Ghi nhận ra về</option></select></label>
        <a href="/dang-nhap?next=%2Fthanh-vien%2Fdiem-danh">Đăng nhập hội viên</a>
      </>}
      <button className="btn btn-primary" disabled={!token || busy}>{guest ? "Xác nhận tham dự" : "Điểm danh"}</button>
    </form>
  </div></section>;
}
