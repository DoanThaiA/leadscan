"use client";

import { useCallback, useEffect, useState } from "react";

import { useAdmin } from "@/components/admin/AdminContext";
import ResourcesNav from "@/components/admin/resources/ResourcesNav";
import { Dialog, Field, Skeleton } from "@/components/admin/ui";
import { api, errMsg } from "@/lib/admin/api";
import { fmtDateTime, fmtNum } from "@/lib/admin/format";

interface IssueRow {
  id: number;
  week: string;
  subject: string;
  status: string;
  recipients: number;
  sent_at: string | null;
}

interface Listing {
  subscribers: Record<"pending" | "active" | "unsubscribed", number>;
  statuses: Record<string, string>;
  items: IssueRow[];
  this_week: string;
}

type Option = { id: number | string; label: string };

interface Issue extends IssueRow {
  failed: number;
  intro: string;
  opportunities: number[];
  resource_id: number | null;
  event_ids: number[];
  tool: string;
  preview: string;
  options: { opportunities: Option[]; resources: Option[]; events: Option[]; tools: Option[] };
}

const fmtWeek = (w: string) => w.split("-").reverse().join("/");

function Picks({ options, value, onChange, max }: { options: Option[]; value: number[]; onChange: (v: number[]) => void; max: number }) {
  if (!options.length) return <div className="muted">Không có mục nào.</div>;
  return (
    <div className="rs-nl-pick">
      {options.map((o) => {
        const on = value.includes(Number(o.id));
        return (
          <label key={o.id}>
            <input type="checkbox" checked={on} disabled={!on && value.length >= max}
              onChange={() => onChange(on ? value.filter((x) => x !== o.id) : [...value, Number(o.id)])} />
            <span>{o.label}</span>
          </label>
        );
      })}
    </div>
  );
}

/** Bản tin tuần: máy ghép bản nháp 7h sáng thứ Hai → sửa lời mở đầu, chọn lại mục, gửi thử cho mình, rồi gửi tất cả. */
export default function NewsletterPage() {
  const { user } = useAdmin();
  const canSend = user.permissions.includes("newsletter.send");
  const [list, setList] = useState<Listing | null>(null);
  const [issue, setIssue] = useState<Issue | null>(null);
  const [busy, setBusy] = useState("");
  const [note, setNote] = useState("");
  const [error, setError] = useState("");
  const [confirming, setConfirming] = useState(false);

  const load = useCallback(() => api.get<Listing>("/newsletter").then(setList, (e) => setError(errMsg(e))), []);
  useEffect(() => {
    document.title = "Bản tin · Thư viện tài nguyên";
    load();
  }, [load]);

  async function run<T>(label: string, fn: () => Promise<T>, ok?: (r: T) => string) {
    setBusy(label);
    setError("");
    setNote("");
    try {
      const r = await fn();
      if (ok) setNote(ok(r));
      return r;
    } catch (e) {
      setError(errMsg(e));
    } finally {
      setBusy("");
    }
  }

  const open = (id: number) => run("open", () => api.get<Issue>(`/newsletter/${id}`)).then((d) => d && setIssue(d));
  const draft = () => run("draft", () => api.post<IssueRow>("/newsletter/draft")).then((d) => d && (load(), open(d.id)));
  const set = (patch: Partial<Issue>) => setIssue((i) => (i ? { ...i, ...patch } : i));

  async function save() {
    if (!issue) return;
    const d = await run("save", () => api.put<Issue>(`/newsletter/${issue.id}`, {
      subject: issue.subject, intro: issue.intro, opportunities: issue.opportunities, resource_id: issue.resource_id,
      event_ids: issue.event_ids, tool: issue.tool,
    }), () => "Đã lưu.");
    if (d) {
      setIssue(d);
      load();
    }
  }

  async function sendAll() {
    if (!issue) return;
    setConfirming(false);
    const d = await run("send", () => api.post<IssueRow>(`/newsletter/${issue.id}/send`), () => "Đang gửi — tải lại sau ít phút để xem số người đã nhận.");
    if (d) {
      set({ status: d.status });
      load();
    }
  }

  const editable = canSend && issue?.status === "draft";

  return (
    <>
      <div className="adm-head">
        <div><h1>Thư viện tài nguyên</h1><p>Bản tin sáng thứ Hai: 5 cơ hội mới + 1 tài liệu + sự kiện + công cụ của tuần. Máy ghép bản nháp lúc 7h, người duyệt bấm gửi.</p></div>
        {canSend ? <button className="adm-btn primary" onClick={draft} disabled={!!busy}>{busy === "draft" ? "Đang ghép…" : "Bản nháp tuần này"}</button> : null}
      </div>
      <ResourcesNav />
      {error ? <div className="adm-alert" style={{ marginBottom: 16 }}>{error}</div> : null}
      {note ? <div className="adm-alert ok" style={{ marginBottom: 16 }}>{note}</div> : null}
      {!list ? <Skeleton h={200} /> : (
        <div className="adm-grid side">
          <section className="adm-card">
            {!issue ? (
              <div className="adm-empty">Chọn một số bản tin bên phải{canSend ? " hoặc bấm “Bản nháp tuần này”" : ""}.</div>
            ) : (
              <>
                <div className="hd">
                  <h2>Tuần {fmtWeek(issue.week)} · {list.statuses[issue.status]}</h2>
                  {canSend ? (
                    <div className="adm-actions">
                      <button className="adm-btn sm" onClick={() => run("test", () => api.post<{ to: string }>(`/newsletter/${issue.id}/test`), (r) => `Đã gửi thử tới ${r.to}.`)}
                        disabled={!!busy}>{busy === "test" ? "Đang gửi…" : "Gửi thử cho tôi"}</button>
                      {editable ? <button className="adm-btn sm primary" onClick={() => setConfirming(true)} disabled={!!busy}>Gửi tất cả</button> : null}
                      {issue.status === "partial" ? (
                        <button className="adm-btn sm primary" onClick={sendAll} disabled={!!busy}>{busy === "send" ? "Đang gửi…" : `Gửi lại ${fmtNum(issue.failed)} email lỗi`}</button>
                      ) : null}
                    </div>
                  ) : null}
                </div>
                <div className="bd">
                  <div className="adm-form">
                    <Field label="Tiêu đề email" full>
                      <input className="adm-input" value={issue.subject} maxLength={200} disabled={!editable} onChange={(e) => set({ subject: e.target.value })} />
                    </Field>
                    <Field label="Lời mở đầu" full>
                      <textarea className="adm-input" rows={4} value={issue.intro} maxLength={2000} disabled={!editable} onChange={(e) => set({ intro: e.target.value })} />
                    </Field>
                    {editable ? (
                      <>
                        <Field label={`Cơ hội (${issue.opportunities.length}/10)`} full>
                          <Picks options={issue.options.opportunities} value={issue.opportunities} onChange={(v) => set({ opportunities: v })} max={10} />
                        </Field>
                        <Field label="Tài liệu đáng đọc">
                          <select className="adm-input" value={issue.resource_id ?? ""} onChange={(e) => set({ resource_id: e.target.value ? Number(e.target.value) : null })}>
                            <option value="">— Không có —</option>
                            {issue.options.resources.map((o) => <option key={o.id} value={o.id}>{o.label}</option>)}
                          </select>
                        </Field>
                        <Field label="Công cụ của tuần">
                          <select className="adm-input" value={issue.tool} onChange={(e) => set({ tool: e.target.value })}>
                            <option value="">— Không có —</option>
                            {issue.options.tools.map((o) => <option key={o.id} value={o.id}>{o.label}</option>)}
                          </select>
                        </Field>
                        <Field label={`Sự kiện (${issue.event_ids.length}/5)`} full>
                          <Picks options={issue.options.events} value={issue.event_ids} onChange={(v) => set({ event_ids: v })} max={5} />
                        </Field>
                        <div className="full adm-actions">
                          <button className="adm-btn primary" onClick={save} disabled={!!busy}>{busy === "save" ? "Đang lưu…" : "Lưu & xem trước"}</button>
                        </div>
                      </>
                    ) : null}
                    <Field label="Xem trước (bản chữ; email có giao diện LeadScan)" full>
                      <pre className="rs-nl-preview">{issue.preview}</pre>
                    </Field>
                  </div>
                </div>
              </>
            )}
          </section>

          <aside className="adm-card">
            <div className="hd"><h2>Người nhận</h2></div>
            <div className="bd">
              <b style={{ fontSize: 24 }}>{fmtNum(list.subscribers.active)}</b> đang nhận
              <div className="muted">{fmtNum(list.subscribers.pending)} chờ xác nhận · {fmtNum(list.subscribers.unsubscribed)} đã huỷ</div>
            </div>
            <div className="hd"><h2>Các số bản tin</h2></div>
            {!list.items.length ? <div className="adm-empty">Chưa có số nào.</div> : (
              <table className="adm-table">
                <tbody>
                  {list.items.map((i) => (
                    <tr key={i.id} onClick={() => open(i.id)} style={{ cursor: "pointer" }} className={issue?.id === i.id ? "on" : undefined}>
                      <td><b>Tuần {fmtWeek(i.week)}</b><div className="sub">{i.subject}</div></td>
                      <td className="sub" style={{ whiteSpace: "nowrap" }}>
                        {list.statuses[i.status]}{i.status === "sent" || i.status === "partial" ? ` · ${fmtNum(i.recipients)} người` : ""}
                        {i.sent_at ? <div>{fmtDateTime(i.sent_at)}</div> : null}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
          </aside>
        </div>
      )}

      <Dialog open={confirming} title="Gửi bản tin tới mọi người đang nhận?" onClose={() => setConfirming(false)}
        footer={<><button className="adm-btn" onClick={() => setConfirming(false)}>Huỷ</button><button className="adm-btn primary" onClick={sendAll}>Gửi {fmtNum(list?.subscribers.active ?? 0)} email</button></>}>
        <p>Gửi “{issue?.subject}” tới {fmtNum(list?.subscribers.active ?? 0)} người. Đã gửi thì không sửa hay thu hồi được — nên bấm “Gửi thử cho tôi” trước.</p>
      </Dialog>
    </>
  );
}
