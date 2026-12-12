"use client";

import { type FormEvent, useEffect, useState } from "react";
import { RichText } from "@/components/careers/RichText";
import { useAdmin } from "@/components/admin/AdminContext";
import { errMsg } from "@/lib/api";
import { api } from "@/lib/admin/api";
import { meetingTime, memberApi } from "@/lib/epc-member-client";

export type ActivityKind = "course" | "orientation" | "report" | "group" | "international" | "tour";
type Activity = { id: number; kind: ActivityKind; title: string; summary: string; content: string; language: string; venue: string;
  starts_at: string | null; ends_at: string | null; published: boolean; enrolled: boolean; completed_at: string | null };
type Partner = { id: number; chapter_id: number; company: string; country: string; representative: string; registration: string;
  references: string; screening: string; status: "pending" | "approved" | "rejected" };
type Roster = { account_id: number; company: string; completed_at: string | null };
const kinds: Record<ActivityKind, string> = { course: "Đào tạo", orientation: "Định hướng hội viên (4 giờ)", report: "Báo cáo thị trường",
  group: "Nhóm chuỗi giá trị", international: "Phiên quốc tế", tour: "Đoàn khảo sát" };

export function useEpcData<T>(load: () => Promise<T>, key: string) {
  const [data, setData] = useState<T | null>(null);
  const [error, setError] = useState("");
  const [message, setMessage] = useState("");
  const [busy, setBusy] = useState(false);
  useEffect(() => {
    let alive = true;
    load().then((r) => { if (alive) setData(r); }, (e) => { if (alive) setError(errMsg(e)); });
    return () => { alive = false; };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [key]);
  const run = async (action: () => Promise<unknown>, success: string) => {
    setBusy(true); setError(""); setMessage("");
    try { await action(); setData(await load()); setMessage(success); }
    catch (e) { setError(errMsg(e)); }
    finally { setBusy(false); }
  };
  return { data, error, message, busy, run };
}

export function EpcFlash({ error, message, admin }: { error: string; message: string; admin?: boolean }) {
  return <>{error ? <p className={admin ? "adm-alert" : "form-alert show"} role="alert">{error}</p> : null}
    {message ? <p className={admin ? "adm-alert ok" : "ep-note"} role="status">{message}</p> : null}</>;
}

function GroupPosts({ id }: { id: number }) {
  const url = `/activities/${id}/messages`;
  const d = useEpcData(() => memberApi.get<{ items: { id: number; company: string; message: string }[] }>(url), url);
  return <details><summary>Trao đổi trong nhóm</summary>
    <EpcFlash {...d} />
    <ul>{d.data?.items.map((m) => <li key={m.id}><b>{m.company}</b><p>{m.message}</p></li>)}</ul>
    <form className="ep-portal-form" onSubmit={(e) => {
      e.preventDefault();
      const form = e.currentTarget, message = new FormData(form).get("message");
      void d.run(async () => { await memberApi.post(url, { message }); form.reset(); }, "Đã gửi trao đổi.");
    }}>
      <label className="fld">Trao đổi<textarea name="message" maxLength={3500} minLength={2} required /></label>
      <button className="btn btn-outline" disabled={d.busy}>Gửi</button>
    </form>
  </details>;
}

function MemberActivities({ kind }: { kind: ActivityKind }) {
  const url = `/activities?kind=${kind}`;
  const d = useEpcData(() => memberApi.get<{ items: Activity[] }>(url), url);
  return <>
    <EpcFlash {...d} />
    {d.data?.items.length ? <ul className="ep-cards">{d.data.items.map((p) => <li key={p.id} className="ep-card">
      <h2>{p.title}</h2><p>{p.summary}</p>
      {p.starts_at ? <p>{meetingTime(p.starts_at)}{p.venue ? ` · ${p.venue}` : ""}</p> : null}
      {p.language !== "vi" ? <p>{p.language === "vi-en" ? "Việt – Anh" : "Việt – Trung"}</p> : null}
      <details><summary>{kind === "report" ? "Đọc báo cáo đầy đủ" : "Xem chi tiết"}</summary><RichText text={p.content} /></details>
      {p.completed_at ? <p><b>Đã hoàn tất</b> · {meetingTime(p.completed_at)}</p>
        : p.enrolled ? <p>Đã đăng ký</p>
          : kind !== "report" && (!p.ends_at || new Date(p.ends_at).getTime() >= Date.now()) ?
            <button className="btn btn-primary" disabled={d.busy} onClick={() =>
              d.run(() => memberApi.post(`/activities/${p.id}/enrol`), "Đã ghi nhận đăng ký.")}>{kind === "group" ? "Tham gia nhóm" : "Đăng ký tham gia"}</button> : null}
      {kind === "group" && p.enrolled ? <GroupPosts id={p.id} /> : null}
    </li>)}</ul> : <p className="ep-note">{d.data ? "Chi hội chưa công bố nội dung này." : "Đang tải…"}</p>}
  </>;
}

export function EpcActivityContent({ path }: { path: string }) {
  if (path === "/thanh-vien/dao-tao") return <><h2>Định hướng hội viên</h2><MemberActivities kind="orientation" /><h2>Các khóa chuyên đề</h2><MemberActivities kind="course" /></>;
  const kind = ({ "/thanh-vien/bao-cao": "report", "/thanh-vien/nhom-chuoi-gia-tri": "group",
    "/thanh-vien/phien-quoc-te": "international", "/thanh-vien/doan-khao-sat": "tour" } as Record<string, ActivityKind>)[path];
  return kind ? <MemberActivities kind={kind} /> : null;
}

function ActivityRoster({ id, edit }: { id: number; edit: boolean }) {
  const url = `/epc/activities/${id}`;
  const d = useEpcData(() => api.get<{ items: Roster[] }>(`${url}/roster`), url);
  return <>
    <EpcFlash {...d} admin />
    {d.data?.items.length ? <ul>{d.data.items.map((a) => <li key={a.account_id}>{a.company} (#{a.account_id}) · {a.completed_at ? "Đã hoàn tất" : "Đã đăng ký"}
      {edit && !a.completed_at ? <button className="adm-btn sm" disabled={d.busy} onClick={() =>
        d.run(() => api.post(`${url}/complete/${a.account_id}`), "Đã xác nhận hoàn tất.")}>Xác nhận hoàn tất</button> : null}
    </li>)}</ul> : <p>Chưa có người đăng ký.</p>}
  </>;
}

export type ChapterOption = { id: number; name: string };
export function ChapterSelect({ chapters, value, change }: { chapters?: ChapterOption[]; value?: string; change?: (s: string) => void }) {
  return <label className="fld">Chi hội<select className="adm-input" name="chapter_id" required value={value}
    onChange={change ? (e) => change(e.target.value) : undefined}>
    <option value="">Chọn Chi hội</option>{chapters?.map((c) => <option value={c.id} key={c.id}>{c.name}</option>)}
  </select></label>;
}

export function EpcActivityAdmin({ international = false }: { international?: boolean }) {
  const { can } = useAdmin();
  const edit = can("epc_activities.edit");
  const read = () => api.get<{ items: Activity[]; chapters: ChapterOption[]; partners: Partner[] }>("/epc/activities");
  const d = useEpcData(read, "activities-admin");
  const [kind, setKind] = useState<ActivityKind>(international ? "international" : "course");
  const [chapter, setChapter] = useState("");
  const [roster, setRoster] = useState(0);
  const visible = (k: string) => ["international", "tour"].includes(k) === international;
  function submit(e: FormEvent<HTMLFormElement>, partner: boolean) {
    e.preventDefault();
    const form = e.currentTarget, f = Object.fromEntries(new FormData(form));
    void d.run(async () => {
      if (partner) await api.post("/epc/international-partners", { ...f, chapter_id: Number(f.chapter_id) });
      else await api.post("/epc/activities", { ...f, kind, chapter_id: Number(f.chapter_id), partner_id: Number(f.partner_id) || null,
        starts_at: f.starts_at || null, ends_at: f.ends_at || null });
      form.reset();
    }, partner ? "Đã ghi nhận hồ sơ thẩm định." : "Đã tạo bản nháp.");
  }
  return <>
    <div className="adm-head"><div><h1>{international ? "Đối tác và chương trình quốc tế" : "Đào tạo và nhóm ngành"}</h1></div></div>
    <EpcFlash {...d} admin />
    {international ? <div className="adm-card"><div className="hd"><h2>Thẩm định đối tác</h2></div>
      {edit ? <form className="adm-form bd" onSubmit={(e) => submit(e, true)}>
        <ChapterSelect chapters={d.data?.chapters} />
        <label className="fld">Doanh nghiệp<input className="adm-input" name="company" maxLength={200} required /></label>
        <label className="fld">Quốc gia / vùng lãnh thổ<input className="adm-input" name="country" maxLength={100} required /></label>
        <label className="fld">Giấy đăng ký kinh doanh<input className="adm-input" name="registration" maxLength={250} required /></label>
        <label className="fld">Người đại diện<input className="adm-input" name="representative" maxLength={180} required /></label>
        <label className="fld full">Tham chiếu thương mại<textarea className="adm-input" name="references" maxLength={6000} required /></label>
        <label className="fld full">Kết quả rà soát và căn cứ<textarea className="adm-input" name="screening" maxLength={6000} required /></label>
        <button className="adm-btn primary" disabled={d.busy}>Lưu hồ sơ</button>
      </form> : null}
      <div className="bd">{d.data?.partners.map((p) => <details key={p.id}>
        <summary>{p.company}, {p.country} · {p.status === "approved" ? "Đã thẩm định" : p.status === "rejected" ? "Đã từ chối" : "Chờ thẩm định"}</summary>
        <p>{p.registration} · {p.representative}</p><p>{p.references}</p><p>{p.screening}</p>
        {edit ? <>
          <button className="adm-btn sm" disabled={d.busy} onClick={() => d.run(() =>
            api.patch(`/epc/international-partners/${p.id}`, { status: "approved" }), "Đã thông qua hồ sơ.")}>Thông qua</button>
          <button className="adm-btn sm" disabled={d.busy} onClick={() => d.run(() =>
            api.patch(`/epc/international-partners/${p.id}`, { status: "rejected" }), "Đã từ chối hồ sơ.")}>Từ chối</button>
        </> : null}
      </details>)}</div>
    </div> : null}
    {edit ? <div className="adm-card"><div className="hd"><h2>Tạo hoạt động</h2></div>
      <form className="adm-form bd" onSubmit={(e) => submit(e, false)}>
        <ChapterSelect chapters={d.data?.chapters} value={chapter} change={setChapter} />
        <label className="fld">Loại hoạt động<select className="adm-input" value={kind} onChange={(e) => setKind(e.target.value as ActivityKind)}>
          {Object.entries(kinds).filter(([k]) => visible(k)).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select></label>
        <label className="fld">Tiêu đề<input className="adm-input" required name="title" maxLength={200} /></label>
        <label className="fld">Địa điểm hoặc phòng họp<input className="adm-input" name="venue" maxLength={200} /></label>
        <label className="fld">Bắt đầu (giờ Việt Nam)<input className="adm-input" name="starts_at" type="datetime-local" required={!["report", "group"].includes(kind)} /></label>
        <label className="fld">Kết thúc (giờ Việt Nam)<input className="adm-input" name="ends_at" type="datetime-local" required={!["report", "group"].includes(kind)} /></label>
        {international ? <>
          <label className="fld">Ngôn ngữ<select className="adm-input" name="language">
            {kind !== "international" ? <option value="vi">Tiếng Việt</option> : null}<option value="vi-en">Việt – Anh</option><option value="vi-zh">Việt – Trung</option>
          </select></label>
          <label className="fld">Đối tác đã thẩm định<select className="adm-input" name="partner_id" required={kind === "international"} key={chapter}>
            <option value="">Chọn đối tác</option>{d.data?.partners.filter((p) => p.chapter_id === Number(chapter) && p.status === "approved")
              .map((p) => <option key={p.id} value={p.id}>{p.company}</option>)}</select></label>
        </> : null}
        <label className="fld full">Tóm tắt công khai<textarea className="adm-input" required name="summary" maxLength={3000} /></label>
        <label className="fld full">Nội dung dành cho hội viên<textarea className="adm-input" required name="content" maxLength={16000} rows={5} /></label>
        <button className="adm-btn primary" disabled={d.busy}>Tạo bản nháp</button>
      </form></div> : null}
    <div className="adm-card"><div className="hd"><h2>Hoạt động đã nhập</h2></div><div className="bd">
      {d.data?.items.filter((p) => visible(p.kind)).map((p) => <div key={p.id}>
        <h3>{p.title}</h3><p>{kinds[p.kind]} · {p.published ? "Đã công bố" : "Bản nháp"}</p>
        {edit && !p.published ? <button className="adm-btn sm" disabled={d.busy} onClick={() => d.run(() =>
          api.post(`/epc/activities/${p.id}/publish`), "Đã công bố hoạt động.")}>Công bố</button> : null}
        {edit && p.published ? <button className="adm-btn sm" disabled={d.busy} onClick={() => d.run(() =>
          api.post(`/epc/activities/${p.id}/unpublish`), "Đã gỡ hoạt động khỏi lịch.")}>Gỡ công bố</button> : null}
        {p.kind !== "report" && p.published ? <button className="adm-btn sm" onClick={() => setRoster(roster === p.id ? 0 : p.id)}>Danh sách đăng ký</button> : null}
        {roster === p.id ? <ActivityRoster key={p.id} id={p.id} edit={edit} /> : null}
      </div>)}
    </div></div>
  </>;
}
