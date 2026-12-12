"use client";

import { type FormEvent, useEffect, useState } from "react";
import { RichText } from "@/components/careers/RichText";
import { errMsg } from "@/lib/api";
import { type EpcProfile, dateLabel, memberApi } from "@/lib/epc-member-client";
import { vnd } from "@/lib/epc";

export const resultLabels = { revenue: "Doanh thu mới", savings: "Chi phí tiết kiệm", capital: "Vốn và ưu đãi" };
export const resultStatus = { peer_pending: "Chờ người trao xác nhận", pending: "Chờ ban thư ký", approved: "Đã kiểm chứng", rejected: "Từ chối" };
export const scoreColor = { green: "Xanh", yellow: "Vàng", red: "Đỏ", gray: "Xám" };
export const privacyLabels = { club: "Công khai CLB", limited: "Hạn chế", secret: "Mật" };
export type ResultRow = { id: number; title: string; kind: keyof typeof resultLabels; status: keyof typeof resultStatus;
  value: number; evidence: string; happened_on: string; public_consent: boolean; decision: string; story: string };
export type Doc = { id: number; title: string; version: string; privacy: keyof typeof privacyLabels; terms: string;
  signed_at?: string; opened_at?: string; requires_nda: boolean; content?: string };
type Score = { chapter_id: number; period: string; score: number; color: keyof typeof scoreColor; closed_at: string | null;
  components: { attendance_percent: number; owner_attendance_percent: number; owner_at_factory: boolean; referrals: number; one_to_one: number; guests: number } };
type LoadState<T> = { data: T | null; error: string; done: string; work: (f: () => Promise<unknown>, success: string) => Promise<void> };

function useData<T>(path: string): LoadState<T> {
  const [data, setData] = useState<T | null>(null);
  const [error, setError] = useState("");
  const [done, setDone] = useState("");
  useEffect(() => {
    let active = true;
    memberApi.get<T>(path).then((d) => { if (active) setData(d); }, (e) => { if (active) setError(errMsg(e)); });
    return () => { active = false; };
  }, [path]);
  const work = async (f: () => Promise<unknown>, success: string) => {
    setDone("");
    setError("");
    try { await f(); setData(await memberApi.get<T>(path)); setDone(success); }
    catch (e) { setError(errMsg(e)); }
  };
  return { data, error, done, work };
}

function Flash({ error, done }: { error: string; done: string }) {
  return <>{error ? <p className="form-alert show" role="alert">{error}</p> : null}
    {done ? <p className="ep-note" role="status">{done}</p> : null}</>;
}

function Results({ profile }: { profile: EpcProfile }) {
  const d = useData<{ items: ResultRow[]; referrals: { id: number; title: string }[] }>("/results");
  const peer = useData<{ items: { id: number; title: string; kind: keyof typeof resultLabels }[] }>("/results/confirmations");
  const [busy, setBusy] = useState(false);
  const [publicStory, setPublicStory] = useState(false);
  async function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const form = e.currentTarget;
    const f = Object.fromEntries(new FormData(form));
    setBusy(true);
    await d.work(async () => {
      await memberApi.post("/results", { ...f, chapter_id: Number(f.chapter_id), value: Number(f.value),
        referral_id: Number(f.referral_id) || null, public_consent: publicStory });
      form.reset();
      setPublicStory(false);
    }, "Đã gửi kết quả để xác nhận.");
    setBusy(false);
  }
  return <>
    <Flash error={d.error || peer.error} done={d.done || peer.done} />
    {peer.data?.items.length ? <section><h2>Giao dịch từ cơ hội bạn trao</h2><ul className="ep-cards">{peer.data.items.map((r) =>
      <li className="ep-card" key={r.id}><h3>{r.title}</h3><p>{resultLabels[r.kind]}</p>
        <button className="btn btn-outline" onClick={() => peer.work(() => memberApi.post(`/results/${r.id}/confirm`), "Đã xác nhận giao dịch.")}>Xác nhận</button>
      </li>)}</ul></section> : null}
    <form className="form-card ep-form ep-portal-form" onSubmit={submit}>
      <h2>Khai kết quả</h2>
      <label className="fld">Chi hội<select name="chapter_id" required><option value="">Chọn Chi hội</option>
        {profile.chapters.map((c) => <option value={c.id} key={c.id}>{c.name}</option>)}</select></label>
      <label className="fld">Loại giá trị<select name="kind">{Object.entries(resultLabels).map(([k, v]) => <option value={k} key={k}>{v}</option>)}</select></label>
      <label className="fld">Tiêu đề<input name="title" required minLength={3} maxLength={180} /></label>
      <label className="fld">Giá trị trước VAT (VNĐ)<input name="value" required type="number" min={1} max={1000000000000000} /></label>
      <label className="fld">Ngày phát sinh<input name="happened_on" required type="date" /></label>
      <label className="fld">Cơ hội liên quan<select name="referral_id"><option value="">Không liên kết</option>
        {d.data?.referrals.map((r) => <option value={r.id} key={r.id}>{r.title}</option>)}</select></label>
      <label className="fld">Căn cứ kiểm chứng<textarea name="evidence" required minLength={5} maxLength={6000}
        placeholder="Số hợp đồng, PO, hóa đơn hoặc căn cứ tính chi phí trước và sau trong 12 tháng đầu" /></label>
      <label className="agree"><input type="checkbox" checked={publicStory} onChange={(e) => setPublicStory(e.target.checked)} />Tôi đồng ý công bố nội dung tóm tắt sau khi ban thư ký kiểm chứng.</label>
      {publicStory ? <label className="fld">Tóm tắt có thể công bố<textarea name="story" required maxLength={5000} /></label> : null}
      <button className="btn btn-primary" disabled={busy}>Gửi kết quả</button>
    </form>
    <ul className="ep-cards">{d.data?.items.map((r) => <li className="ep-card" key={r.id}>
      <h3>{r.title}</h3><p>{resultLabels[r.kind]} · {vnd(r.value)} · {dateLabel(r.happened_on)}</p><p>{resultStatus[r.status]}</p>
      {r.decision ? <p>{r.decision}</p> : null}
      {r.public_consent ? <button className="btn btn-outline" onClick={() => d.work(() => memberApi.post(`/results/${r.id}/privacy`),
        "Đã rút đồng ý công bố.")}>Rút đồng ý công bố</button> : null}
    </li>)}</ul>
  </>;
}

function Scores({ profile }: { profile: EpcProfile }) {
  const d = useData<{ items: Score[]; renewal_eligible_chapters: number[] }>("/scores");
  return <>
    <Flash error={d.error} done="" />
    <p className="ep-note">Điểm tạm tính theo công thức thí điểm. Ban thư ký xác nhận điểm vào cuối kỳ 6 tháng.</p>
    {d.data?.renewal_eligible_chapters.length ? <p className="ep-note">Xanh hai kỳ liên tiếp. Ban thư ký có thể áp dụng ưu đãi gia hạn theo biểu phí đã duyệt.</p> : null}
    {d.data?.items.length ? <ul className="ep-cards">{d.data.items.map((r) => <li className="ep-card" key={`${r.chapter_id}:${r.period}`}>
      <h2>{r.period} · {profile.chapters.find((c) => c.id === r.chapter_id)?.name ?? "Chi hội EPC"}</h2>
      <p><b>{r.score}/100 · {scoreColor[r.color]}</b> · {r.closed_at ? "Đã chốt" : "Tạm tính"}</p>
      <p>{r.components.attendance_percent}% chuyên cần, {r.components.owner_attendance_percent}% chủ nhà máy tự dự</p>
      <p>{r.components.referrals} cơ hội trao, {r.components.one_to_one} buổi 1-1, {r.components.guests} khách mời đã dự</p>
    </li>)}</ul> : <p className="ep-note">Chưa có dữ liệu bảng điểm.</p>}
  </>;
}

function Documents() {
  const d = useData<{ items: Doc[] }>("/documents");
  const [active, setActive] = useState<Doc | null>(null);
  async function sign(e: FormEvent<HTMLFormElement>, r: Doc) {
    e.preventDefault();
    const f = new FormData(e.currentTarget);
    await d.work(() => memberApi.post(`/documents/${r.id}/sign`, { version: r.version, name: f.get("name"), accept: f.get("accept") === "on" }),
      "Đã ghi nhận cam kết.");
  }
  return <>
    <Flash error={d.error} done={d.done} />
    {d.data?.items.length ? <ul className="ep-cards">{d.data.items.map((r) => <li className="ep-card" key={r.id}>
      <h2>{r.title}</h2><p>{privacyLabels[r.privacy]} · {r.version}</p>
      {r.requires_nda && !r.signed_at ? <details><summary>Đọc và ký cam kết</summary><RichText text={r.terms} />
        <form className="ep-portal-form" onSubmit={(e) => sign(e, r)}>
          <label className="fld">Họ tên người ký<input name="name" required minLength={2} maxLength={150} /></label>
          <label className="agree"><input name="accept" type="checkbox" required />Tôi đồng ý với nội dung cam kết này.</label>
          <button className="btn btn-outline">Ký cam kết</button>
        </form>
      </details> : <button className="btn btn-outline" onClick={() =>
        d.work(async () => { setActive(await memberApi.post<Doc>(`/documents/${r.id}/open`)); }, "Đã mở tài liệu.")}>Mở tài liệu</button>}
    </li>)}</ul> : <p className="ep-note">Chưa có tài liệu dành cho bạn.</p>}
    {active ? <article className="ep-card"><h2>{active.title}</h2><RichText text={active.content ?? ""} /></article> : null}
  </>;
}

export function EpcResultsContent({ path, profile }: { path: string; profile: EpcProfile }) {
  if (path === "/thanh-vien/ket-qua") return <Results profile={profile} />;
  if (path === "/thanh-vien/bang-diem") return <Scores profile={profile} />;
  if (path === "/thanh-vien/tai-lieu") return <Documents />;
  return null;
}
