"use client";

import { type ChangeEvent, useCallback, useEffect, useRef, useState } from "react";

import { Dialog, Icon } from "@/components/admin/ui";
import { api, errMsg } from "@/lib/admin/api";
import { fmtDateTime, fmtNum } from "@/lib/admin/format";
import { anchorLabel } from "@/lib/resources";
import { type AiDraft, flagLabel, type PlaybookFlag, type PlaybookItem, type ResourceAssetAdmin, type SourceFull, type SourceItem } from "@/lib/resources-admin";

const BUSY = new Set(["queued", "running"]);
const STATUS_CLASS: Record<string, string> = { queued: "s-contacted", running: "s-contacted", draft: "s-new", approved: "s-active", rejected: "s-rejected", failed: "s-rejected" };

/**
 * AI soạn playbook (trong trang soạn tài liệu): chữ nguồn → AI soạn (chạy nền 1–3 phút) → xem bản nháp + cờ không khớp nguồn
 * → nạp vào form để người duyệt sửa rồi Lưu. AI không tự đăng, không tự ghi vào tài liệu.
 */
export default function AiPanel({
  rid, assets, onLoad, onTitle, loadedId,
}: {
  rid: number;
  assets: ResourceAssetAdmin[];
  onLoad: (draft: AiDraft, playbookId: number, flags: PlaybookFlag[]) => void;
  onTitle: (title: string) => void;
  loadedId: number | null;
}) {
  const [sources, setSources] = useState<SourceItem[] | null>(null);
  const [aiReady, setAiReady] = useState(true);
  const [aiModel, setAiModel] = useState("");
  const [runs, setRuns] = useState<PlaybookItem[]>([]);
  const [busy, setBusy] = useState("");
  const [msg, setMsg] = useState("");
  const [viewing, setViewing] = useState<SourceFull | null>(null);
  const [pasting, setPasting] = useState(false);
  const [open, setOpen] = useState<PlaybookItem | null>(null);
  const fileRef = useRef<HTMLInputElement>(null);
  const base = `/resources/${rid}`;
  const pdfs = assets.filter((a) => a.ext.toLowerCase() === "pdf" && a.status === "ready");

  const loadSources = useCallback(() =>
    api.get<{ items: SourceItem[]; ai_ready: boolean; ai_model: string }>(`${base}/sources`).then((d) => {
      setSources(d.items);
      setAiReady(d.ai_ready);
      setAiModel(d.ai_model);
    }, (e) => setMsg(errMsg(e))), [base]);
  const loadRuns = useCallback(() => api.get<{ items: PlaybookItem[] }>(`${base}/playbooks`).then((d) => setRuns(d.items), () => {}), [base]);

  useEffect(() => {
    loadSources();
    loadRuns();
  }, [loadSources, loadRuns]);

  // đang soạn → hỏi lại mỗi 4 giây tới khi xong
  const running = runs.some((p) => BUSY.has(p.status));
  useEffect(() => {
    if (!running) return;
    const t = setInterval(loadRuns, 4000);
    return () => clearInterval(t);
  }, [running, loadRuns]);

  async function act(key: string, fn: () => Promise<unknown>) {
    setBusy(key);
    setMsg("");
    try {
      await fn();
    } catch (e) {
      setMsg(errMsg(e));
    } finally {
      setBusy("");
    }
  }

  const putText = (kind: "captions" | "text", text: string, filename = "") =>
    act(kind, async () => {
      await api.put(`${base}/sources/${kind}`, { text, filename });
      await loadSources();
    });

  async function pickCaptions(e: ChangeEvent<HTMLInputElement>) {
    const f = e.target.files?.[0];
    e.target.value = "";
    if (f) await putText("captions", await f.text(), f.name);
  }

  const fromPdf = (assetId: number) => act("slides", async () => {
    await api.post(`${base}/sources/slides`, { asset_id: assetId });
    await loadSources();
  });
  const removeSource = (s: SourceItem) => {
    if (confirm(`Xoá nguồn “${s.label}”?`)) void act(`del-${s.kind}`, async () => { await api.del(`${base}/sources/${s.kind}`); await loadSources(); });
  };
  const view = (s: SourceItem) => act(`view-${s.kind}`, async () => setViewing(await api.get<SourceFull>(`${base}/sources/${s.kind}`)));
  const generate = () => act("generate", async () => {
    await api.post(`${base}/generate`);
    await loadRuns();
  });

  return (
    <div className="rs-ai">
      <div className="rs-ai-hd">
        <b><Icon name="spark" size={15} /> AI soạn playbook</b>
        <span className="muted">{aiReady ? aiModel : "Chưa cấu hình khoá AI"}</span>
      </div>
      {msg ? <div className="adm-alert">{msg}</div> : null}

      <div className="rs-ai-sources">
        {sources?.length ? sources.map((s) => (
          <div key={s.kind}>
            <span><b>{s.label}</b>{s.filename ? ` · ${s.filename}` : ""}</span>
            <small className="muted">{fmtNum(s.segments_count)} đoạn · {fmtNum(s.chars)} ký tự{s.redactions ? ` · đã che ${s.redactions} chỗ SĐT / email / số TK` : ""}</small>
            <button type="button" className="adm-btn sm ghost" onClick={() => view(s)} disabled={!!busy}>Xem</button>
            <button type="button" className="adm-btn sm ghost danger" onClick={() => removeSource(s)} disabled={!!busy} aria-label={`Xoá ${s.label}`}><Icon name="trash" size={13} /></button>
          </div>
        )) : <p className="muted">Chưa có chữ nguồn. AI chỉ soạn từ nguồn — không tự nghĩ nội dung.</p>}
      </div>

      <div className="adm-actions" style={{ flexWrap: "wrap" }}>
        <button type="button" className="adm-btn sm" onClick={() => fileRef.current?.click()} disabled={!!busy}>{busy === "captions" ? "Đang đọc…" : "Tải phụ đề .srt / .vtt"}</button>
        <input ref={fileRef} type="file" accept=".srt,.vtt,text/vtt" hidden onChange={pickCaptions} />
        {pdfs.length ? (
          <select className="adm-input" style={{ width: "auto" }} value="" disabled={!!busy} aria-label="Bóc chữ từ PDF" onChange={(e) => e.target.value && fromPdf(Number(e.target.value))}>
            <option value="">{busy === "slides" ? "Đang bóc chữ…" : "Bóc chữ từ PDF slide…"}</option>
            {pdfs.map((a) => <option key={a.id} value={a.id}>{a.title || a.filename}</option>)}
          </select>
        ) : null}
        <button type="button" className="adm-btn sm" onClick={() => setPasting(true)} disabled={!!busy}>Dán chữ</button>
        <button type="button" className="adm-btn sm primary" style={{ marginLeft: "auto" }} onClick={generate} disabled={!!busy || running || !aiReady || !sources?.length}>
          <Icon name="spark" size={14} /> {running ? "AI đang soạn…" : busy === "generate" ? "Đang gửi…" : "AI soạn"}
        </button>
      </div>
      <p className="muted" style={{ fontSize: 12, margin: 0 }}>
        Phụ đề: YouTube Studio → Phụ đề → tải tệp .srt. Slide: tải PDF ở mục Tệp tải về rồi chọn ở đây. Soạn mất 1–3 phút, có thể rời trang.
      </p>

      {runs.length ? (
        <ul className="rs-ai-runs">
          {runs.slice(0, 5).map((p) => (
            <li key={p.id}>
              <span className={`adm-badge ${STATUS_CLASS[p.status] ?? ""}`}>{p.status_label}</span>
              <span className="muted">{fmtDateTime(p.created_at)}{p.requested_by ? ` · ${p.requested_by}` : ""}</span>
              {p.status === "draft" || p.status === "approved" ? (
                <span className={p.flags.length ? "rs-ai-flagcount" : "muted"}>{p.flags.length ? `⚠ ${p.flags.length} chỗ cần kiểm` : "khớp nguồn"}</span>
              ) : null}
              {p.error ? <span className="adm-err">{p.error}</span> : null}
              {p.id === loadedId ? <span className="adm-badge s-active">Đang trong form</span> : null}
              {p.status === "draft" || p.status === "approved" ? <button type="button" className="adm-btn sm" onClick={() => setOpen(p)}>Xem bản AI</button> : null}
            </li>
          ))}
        </ul>
      ) : null}

      {viewing ? <SourceDialog s={viewing} onClose={() => setViewing(null)} /> : null}
      {pasting ? <PasteDialog onClose={() => setPasting(false)} onSave={async (t) => { await putText("text", t); setPasting(false); }} /> : null}
      {open ? (
        <DraftDialog rid={rid} p={open} onClose={() => setOpen(null)} onTitle={onTitle}
          onLoad={(d, flags) => { onLoad(d, open.id, flags); setOpen(null); }}
          onRejected={() => { setOpen(null); loadRuns(); }} />
      ) : null}
    </div>
  );
}

function SourceDialog({ s, onClose }: { s: SourceFull; onClose: () => void }) {
  return (
    <Dialog open wide title={`${s.label}${s.filename ? ` · ${s.filename}` : ""}`} onClose={onClose} footer={<button className="adm-btn" onClick={onClose}>Đóng</button>}>
      <div className="rs-ai-source">
        {s.segments.map((x, i) => <p key={i}>{anchorLabel(x) ? <b>{anchorLabel(x)}</b> : null} {x.text}</p>)}
      </div>
    </Dialog>
  );
}

function PasteDialog({ onClose, onSave }: { onClose: () => void; onSave: (text: string) => Promise<void> }) {
  const [text, setText] = useState("");
  return (
    <Dialog open wide title="Dán chữ nguồn" onClose={onClose}
      footer={<><button className="adm-btn" onClick={onClose}>Huỷ</button><button className="adm-btn primary" disabled={!text.trim()} onClick={() => onSave(text)}>Lưu nguồn</button></>}>
      <p className="muted" style={{ marginTop: 0 }}>Bản ghi buổi nói, nội dung báo cáo… Dòng trống = đoạn mới. Dán lại sẽ thay bản cũ. SĐT, email, số tài khoản được che tự động.</p>
      <textarea className="adm-input" style={{ minHeight: 320 }} value={text} onChange={(e) => setText(e.target.value)} autoFocus />
    </Dialog>
  );
}

/** Xem bản AI soạn trước khi nạp: tóm tắt, số mục, cờ không khớp nguồn, gợi ý tiêu đề. */
function DraftDialog({ rid, p, onClose, onLoad, onTitle, onRejected }: {
  rid: number;
  p: PlaybookItem;
  onClose: () => void;
  onLoad: (d: AiDraft, flags: PlaybookFlag[]) => void;
  onTitle: (t: string) => void;
  onRejected: () => void;
}) {
  const [d, setD] = useState<(PlaybookItem & { data: AiDraft }) | null>(null);
  const [msg, setMsg] = useState("");
  useEffect(() => {
    api.get<PlaybookItem & { data: AiDraft }>(`/resources/${rid}/playbooks/${p.id}`).then(setD, (e) => setMsg(errMsg(e)));
  }, [rid, p.id]);

  async function reject() {
    if (!confirm("Bỏ bản AI soạn này?")) return;
    try {
      await api.post(`/resources/${rid}/playbooks/${p.id}/reject`);
      onRejected();
    } catch (e) {
      setMsg(errMsg(e));
    }
  }

  const c = d?.data.content;
  return (
    <Dialog open wide title="Bản AI soạn" onClose={onClose}
      footer={<>
        {p.status === "draft" ? <button className="adm-btn danger" style={{ marginRight: "auto" }} onClick={reject}>Bỏ bản này</button> : null}
        <button className="adm-btn" onClick={onClose}>Đóng</button>
        <button className="adm-btn primary" disabled={!d} onClick={() => d && onLoad(d.data, d.flags)}>Nạp vào form</button>
      </>}>
      {msg ? <div className="adm-alert">{msg}</div> : null}
      {!d || !c ? <p className="muted">Đang tải…</p> : (
        <div style={{ display: "grid", gap: 14 }}>
          <p className="muted" style={{ margin: 0 }}>
            {c.takeaways.length} ý chính · {c.lessons.length} bài học · {c.numbers.length} con số · {c.caveats.length} trường hợp không áp dụng.
            {" "}{d.model}{d.input_tokens ? ` · ${fmtNum(d.input_tokens + d.output_tokens)} token` : ""}{d.cost_usd ? ` · ${d.cost_usd} USD` : ""}.
            Nạp vào form sẽ <b>thay</b> tóm tắt và nội dung trang đang soạn — chưa lưu cho tới khi bấm Lưu, muốn bỏ thì tải lại trang.
          </p>
          {d.flags.length ? (
            <div className="adm-alert warn">
              <b>{d.flags.length} chỗ không khớp nguồn — kiểm lại trước khi đăng</b> (được đánh dấu ⚠ trong form):
              <ul style={{ margin: "6px 0 0 18px" }}>{d.flags.map((f, i) => <li key={i}><b>{flagLabel(f.path)}</b> — {f.message}</li>)}</ul>
            </div>
          ) : <div className="adm-alert ok">Trích dẫn, con số và mốc đều tìm thấy trong nguồn.</div>}
          {d.data.title_ideas.length ? (
            <div>
              <b>Gợi ý tiêu đề</b>
              <div style={{ display: "grid", gap: 6, marginTop: 6 }}>
                {d.data.title_ideas.map((t) => (
                  <div key={t} style={{ display: "flex", gap: 8, alignItems: "center" }}>
                    <span style={{ flex: 1 }}>{t}</span>
                    <button className="adm-btn sm" onClick={() => onTitle(t)}>Dùng</button>
                  </div>
                ))}
              </div>
            </div>
          ) : null}
          {d.data.summary ? <div><b>Tóm tắt</b><p style={{ whiteSpace: "pre-line", margin: "6px 0 0" }}>{d.data.summary}</p></div> : null}
          {c.takeaways.length ? (
            <div><b>Ý chính</b><ul style={{ margin: "6px 0 0 18px" }}>{c.takeaways.map((t, i) => <li key={i}>{anchorLabel(t) ? `[${anchorLabel(t)}] ` : ""}{t.text}</li>)}</ul></div>
          ) : null}
          {c.lessons.length ? <div><b>Bài học</b><ol style={{ margin: "6px 0 0 18px" }}>{c.lessons.map((l, i) => <li key={i}>{l.title}</li>)}</ol></div> : null}
        </div>
      )}
    </Dialog>
  );
}
