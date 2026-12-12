"use client";

import { type FormEvent, useEffect, useState } from "react";
import { useAdmin } from "@/components/admin/AdminContext";
import { type Doc, type ResultRow, privacyLabels, resultLabels, resultStatus, scoreColor } from "@/components/epc/EpcResults";
import { api, errMsg, qs } from "@/lib/admin/api";
import { vnd } from "@/lib/epc";

type Chapter = { id: number; name: string };
type EpcAdminDoc = Doc & { published: boolean; audit: { account_id: number; name: string; signed_at: string | null; opened_at: string | null }[] };
type EpcAdminScore = { account_id: number; company: string; color: keyof typeof scoreColor; score: number; attendance_percent: number; referrals: number; one_to_one: number; guests: number };

function useAdminList<T>(path: string) {
  const [data, setData] = useState<{ chapters: Chapter[]; items: T[] } | null>(null);
  const [error, setError] = useState("");
  const [status, setStatus] = useState("");
  const [busy, setBusy] = useState(false);
  useEffect(() => {
    let active = true;
    api.get<{ chapters: Chapter[]; items: T[] }>(path).then((d) => { if (active) setData(d); }, (e) => { if (active) setError(errMsg(e)); });
    return () => { active = false; };
  }, [path]);
  const run = async (call: () => Promise<unknown>, ok: string) => {
    setError("");
    setStatus("");
    setBusy(true);
    try { await call(); setData(await api.get(path)); setStatus(ok); }
    catch (e) { setError(errMsg(e)); }
    finally { setBusy(false); }
  };
  return { data, error, status, busy, run };
}

export function ResultsAdmin() {
  const { can } = useAdmin();
  const d = useAdminList<ResultRow>("/epc/results");
  return <>
    <div className="adm-head"><div><h1>Xác nhận kết quả EPC</h1><p>Kiểm chứng doanh thu, tiết kiệm và vốn theo hồ sơ của Chi hội.</p></div></div>
    <Flash error={d.error} status={d.status} />
    {d.data?.items.length ? d.data.items.map((r) => <details className="adm-card" key={r.id}>
      <summary className="hd"><b>{r.title}</b><span>{resultStatus[r.status]}</span></summary>
      <div className="bd adm-form">
        <p>{resultLabels[r.kind]} · {vnd(r.value)} · {r.happened_on}</p>
        <p className="full" style={{ whiteSpace: "pre-wrap" }}>{r.evidence}</p>
        {r.public_consent ? <p className="full">Tóm tắt có thể công bố: {r.story}</p> : null}
        {r.decision ? <p className="full">{r.decision}</p> : null}
        {can("epc_results.edit") && ["peer_pending", "pending"].includes(r.status) ? (
          <form className="adm-form full" onSubmit={(e) => {
            e.preventDefault();
            const f = Object.fromEntries(new FormData(e.currentTarget));
            void d.run(() => api.patch(`/epc/results/${r.id}`, f), "Đã ghi nhận quyết định.");
          }}>
            <label>Quyết định<select className="adm-input" name="status">
              {r.status === "pending" ? <option value="approved">Xác nhận</option> : null}<option value="rejected">Từ chối</option>
            </select></label>
            <label>Căn cứ<input name="decision" className="adm-input" minLength={2} maxLength={1000} required /></label>
            <button className="adm-btn primary" disabled={d.busy}>Lưu</button>
          </form>
        ) : null}
      </div>
    </details>) : <p className="adm-empty">{d.data ? "Chưa có hồ sơ kết quả." : "Đang tải hồ sơ…"}</p>}
  </>;
}

function Flash({ error, status }: { error: string; status: string }) {
  return <>{error ? <p className="adm-alert" role="alert">{error}</p> : null}
    {status ? <p className="adm-alert ok" role="status">{status}</p> : null}</>;
}

export function ScoresAdmin() {
  const { can } = useAdmin();
  const d = useAdminList<ResultRow>("/epc/results");
  const [chapter, setChapter] = useState("");
  const [period, setPeriod] = useState("");
  const [error, setError] = useState("");
  const [status, setStatus] = useState("");
  const [busy, setBusy] = useState(false);
  const [preview, setPreview] = useState<{ items: EpcAdminScore[]; closed: boolean; closeable: boolean; chapter: string; period: string } | null>(null);
  async function check(close: boolean) {
    if (close && (!preview || preview.chapter !== chapter || preview.period !== period)) return;
    setBusy(true);
    setError("");
    setStatus("");
    try {
      if (close) {
        const r = await api.post<{ count: number }>("/epc/scores/close", { chapter_id: Number(chapter), period, confirm: true });
        setStatus(`Đã chốt ${r.count} hồ sơ điểm.`);
      }
      const r = await api.get<Omit<NonNullable<typeof preview>, "chapter" | "period">>(`/epc/scores${qs({ chapter_id:chapter, period })}`);
      setPreview({ ...r, chapter, period });
    } catch (e) { setError(errMsg(e)); }
    finally { setBusy(false); }
  }
  return <>
    <div className="adm-head"><div><h1>Bảng điểm 6 tháng</h1><p>Kiểm tra công thức thí điểm trước khi chốt kỳ.</p></div></div>
    <Flash error={error || d.error} status={status} />
    <div className="adm-card"><div className="bd">
      <form className="adm-form" onSubmit={(e) => { e.preventDefault(); void check(false); }}>
        <label>Chi hội<select value={chapter} required className="adm-input" onChange={(e) => { setChapter(e.target.value); setPreview(null); }}>
          <option value="">Chọn</option>{d.data?.chapters.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}
        </select></label>
        <label>Kỳ đánh giá<input className="adm-input" required placeholder="2027-H1" pattern="20[0-9]{2}-H[12]" value={period}
          onChange={(e) => { setPeriod(e.target.value); setPreview(null); }} /></label>
        <button className="adm-btn" disabled={busy}>Xem bảng điểm</button>
        {preview?.closeable && preview.items.length && !preview.closed && can("epc_results.edit") ?
          <button type="button" className="adm-btn primary" disabled={busy} onClick={() => {
            if (confirm("Chốt bảng điểm cho toàn Chi hội trong kỳ đã chọn?")) void check(true);
          }}>Chốt kỳ</button> : null}
      </form>
    </div>
      {preview ? <div className="adm-table-wrap"><table className="adm-table">
        <thead><tr><th>Doanh nghiệp</th><th>Điểm</th><th>Chuyên cần</th><th>Cơ hội</th><th>Gặp 1-1</th><th>Khách</th></tr></thead>
        <tbody>{preview.items.map((r) => <tr key={r.account_id}><td>{r.company}</td><td>{r.score} · {scoreColor[r.color]}</td>
          <td>{r.attendance_percent}%</td><td>{r.referrals}</td><td>{r.one_to_one}</td><td>{r.guests}</td></tr>)}</tbody>
      </table></div> : null}
    </div>
  </>;
}

export function DocumentsAdmin() {
  const { can } = useAdmin();
  const d = useAdminList<EpcAdminDoc>("/epc/documents");
  async function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const form = e.currentTarget;
    const f = Object.fromEntries(new FormData(form));
    await d.run(async () => {
      await api.post("/epc/documents", { ...f, chapter_id: Number(f.chapter_id), referral_id: Number(f.referral_id) || null,
        allowed_ids: String(f.allowed_ids).split(/[,\s]+/).filter(Boolean).map(Number) });
      form.reset();
    }, "Đã công bố tài liệu.");
  }
  return <>
    <div className="adm-head"><div><h1>Tài liệu và NDA</h1><p>Phân quyền tài liệu và tra cứu người đã ký hoặc mở.</p></div></div>
    <Flash error={d.error} status={d.status} />
    {can("epc_documents.edit") ? <form className="adm-card" onSubmit={submit}>
      <div className="hd"><h2>Tài liệu mới</h2><button className="adm-btn primary" disabled={d.busy}>Công bố</button></div>
      <div className="bd adm-form">
        <label>Chi hội<select name="chapter_id" className="adm-input" required><option value="">Chọn</option>
          {d.data?.chapters.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}</select></label>
        <label>Mức bảo mật<select name="privacy" className="adm-input">
          {Object.entries(privacyLabels).map(([k, v]) => <option value={k} key={k}>{v}</option>)}</select></label>
        <label>Tiêu đề<input name="title" className="adm-input" minLength={3} maxLength={180} required /></label>
        <label>Phiên bản<input name="version" className="adm-input" maxLength={40} required /></label>
        <label>Mã các tài khoản được mở<input name="allowed_ids" className="adm-input" placeholder="Ví dụ 12, 18" /></label>
        <label>Mã cơ hội cấp Mật (nếu có)<input type="number" name="referral_id" className="adm-input" min={1} /></label>
        <label className="full">Nội dung tài liệu<textarea name="content" required maxLength={16000} rows={4} className="adm-input" /></label>
        <label className="full">Cam kết bảo mật cần ký<textarea name="terms" maxLength={10000} rows={4} className="adm-input" /></label>
      </div>
    </form> : null}
    {d.data?.items.map((r) => <details className="adm-card" key={r.id}>
      <summary className="hd"><b>{r.title} · {r.version}</b><span>{r.published ? privacyLabels[r.privacy] : "Đã thu hồi"}</span></summary>
      <div className="bd">
        {r.audit.length ? <ul>{r.audit.map((a) => <li key={a.account_id}>#{a.account_id} {a.name}
          {a.signed_at ? ` · Ký ${a.signed_at}` : ""}{a.opened_at ? ` · Mở ${a.opened_at}` : ""}</li>)}</ul> : <p>Chưa có lượt ký hoặc mở.</p>}
        {r.published && can("epc_documents.edit") ? <button className="adm-btn danger" disabled={d.busy}
          onClick={() => d.run(() => api.post(`/epc/documents/${r.id}/retire`), "Đã thu hồi tài liệu.")}>Thu hồi</button> : null}
      </div>
    </details>)}
  </>;
}
