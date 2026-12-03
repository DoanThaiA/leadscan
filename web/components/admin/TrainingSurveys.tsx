"use client";

import { useCallback, useEffect, useState } from "react";

import { Dialog, Field, Icon, Skeleton } from "@/components/admin/ui";
import { api, errMsg, qs } from "@/lib/admin/api";
import { fmtDate, fmtDateTime, fmtNum, fromNow } from "@/lib/admin/format";
import { REQUEST_STATUS_CLASS } from "@/lib/training";
import { type TrainingSurveyAdmin } from "@/lib/training-survey";

interface Resp {
  total: number;
  items: TrainingSurveyAdmin[];
  counts: Record<string, number>;
}

const PAGE_SIZE = 20;

/** Khảo sát nhu cầu đào tạo gửi từ /khao-sat-dao-tao-ai (tab "Khảo sát nhu cầu" trong /admin/dao-tao) */
export default function TrainingSurveys({ statuses, can }: { statuses: Record<string, string>; can: (p: string) => boolean }) {
  const [status, setStatus] = useState("");
  const [search, setSearch] = useState("");
  const [q, setQ] = useState("");
  const [page, setPage] = useState(1);
  const [d, setD] = useState<Resp | null>(null);
  const [error, setError] = useState("");
  const [open, setOpen] = useState<TrainingSurveyAdmin | null>(null);

  // ?tab=khao-sat&id= mở thẳng khảo sát (link trong email báo về hộp thư đào tạo)
  useEffect(() => {
    const id = new URLSearchParams(location.search).get("id");
    if (id) api.get<TrainingSurveyAdmin>(`/training-surveys/${id}`).then(setOpen, (e) => setError(errMsg(e)));
  }, []);

  useEffect(() => {
    const t = setTimeout(() => { setQ(search.trim()); setPage(1); }, 300);
    return () => clearTimeout(t);
  }, [search]);

  const load = useCallback(() => {
    api.get<Resp>("/training-surveys" + qs({ status, q, page, page_size: PAGE_SIZE })).then(setD, (e) => setError(errMsg(e)));
  }, [status, q, page]);

  useEffect(() => {
    setD(null);
    load();
  }, [load]);

  function changed(s: TrainingSurveyAdmin | null, removedId?: number) {
    setOpen(s);
    if (s) setD((cur) => (cur ? { ...cur, items: cur.items.map((x) => (x.id === s.id ? s : x)) } : cur));
    if (removedId || s) load();
  }

  const all = d ? Object.values(d.counts).reduce((a, b) => a + b, 0) : null;
  const pages = d ? Math.max(1, Math.ceil(d.total / PAGE_SIZE)) : 1;

  return (
    <>
      {error ? <div className="adm-alert" style={{ marginBottom: 16 }}>{error}</div> : null}

      <section className="adm-card">
        <div className="adm-tabs">
          <button className={!status ? "on" : undefined} onClick={() => { setStatus(""); setPage(1); }}>Tất cả{all !== null ? <span>{fmtNum(all)}</span> : null}</button>
          {Object.entries(statuses).map(([k, v]) => (
            <button key={k} className={status === k ? "on" : undefined} onClick={() => { setStatus(k); setPage(1); }}>
              {v}{d ? <span>{fmtNum(d.counts[k] ?? 0)}</span> : null}
            </button>
          ))}
        </div>
        <div className="adm-toolbar">
          <div className="adm-search">
            <Icon name="search" />
            <input className="adm-input" type="search" placeholder="Tìm theo doanh nghiệp, người liên hệ, email, SĐT…" value={search} onChange={(e) => setSearch(e.target.value)} aria-label="Tìm khảo sát" />
          </div>
        </div>
        {!d ? (
          <div className="bd" style={{ display: "grid", gap: 12 }}>{[1, 2, 3, 4].map((i) => <Skeleton key={i} h={36} />)}</div>
        ) : !d.items.length ? (
          <div className="adm-empty">{q || status ? "Không có khảo sát nào khớp bộ lọc." : "Chưa có khảo sát nào. Gửi link khảo sát cho khách để bắt đầu."}</div>
        ) : (
          <div className="adm-table-wrap">
            <table className="adm-table">
              <thead><tr><th>Doanh nghiệp</th><th>Liên hệ</th><th>Học viên</th><th>Trạng thái</th><th>Email</th><th>Nhận lúc</th></tr></thead>
              <tbody>
                {d.items.map((s) => (
                  <tr key={s.id} className="link" onClick={() => setOpen(s)}>
                    <td>
                      <button type="button" className="name" style={{ background: "none", border: 0, padding: 0, font: "inherit", cursor: "pointer", textAlign: "left" }} onClick={(e) => { e.stopPropagation(); setOpen(s); }}>{s.company_name}</button>
                      <div className="sub">{s.industry || "—"}</div>
                    </td>
                    <td>{s.contact_name}<div className="sub">{[s.phone, s.email].filter(Boolean).join(" · ")}</div></td>
                    <td>{fmtNum(s.learners)}<div className="sub">{s.mode}</div></td>
                    <td><span className={`adm-badge ${REQUEST_STATUS_CLASS[s.status] ?? ""}`}>{statuses[s.status] ?? s.status}</span></td>
                    <td>{s.email_sent_at ? <span className="adm-badge s-active">Đã gửi</span> : <span className="adm-badge s-rejected">Chưa gửi</span>}</td>
                    <td style={{ whiteSpace: "nowrap" }} title={fmtDateTime(s.created_at)}>{fromNow(s.created_at)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
        {d && d.total > 0 ? (
          <div className="adm-pager">
            <span>{fmtNum(d.total)} khảo sát{pages > 1 ? ` · trang ${page}/${pages}` : ""}</span>
            {pages > 1 ? (
              <div>
                <button className="adm-btn sm" disabled={page <= 1} onClick={() => setPage(page - 1)}>← Trước</button>
                <button className="adm-btn sm" disabled={page >= pages} onClick={() => setPage(page + 1)}>Sau →</button>
              </div>
            ) : null}
          </div>
        ) : null}
      </section>

      {open ? <SurveyDialog key={open.id} s={open} statuses={statuses} canDelete={can("training.delete")} canEdit={can("training.edit")} onChange={changed} /> : null}
    </>
  );
}

const join = (x?: string[]) => (x?.length ? x.join("; ") : "—");

function SurveyDialog({
  s, statuses, canDelete, canEdit, onChange,
}: {
  s: TrainingSurveyAdmin;
  statuses: Record<string, string>;
  canDelete: boolean;
  canEdit: boolean;
  onChange: (s: TrainingSurveyAdmin | null, removedId?: number) => void;
}) {
  const [status, setStatus] = useState(s.status);
  const [note, setNote] = useState(s.note);
  const [busy, setBusy] = useState("");
  const [msg, setMsg] = useState<{ ok: boolean; text: string } | null>(null);
  const a = s.answers;

  async function run(kind: string, fn: () => Promise<void>) {
    setBusy(kind);
    setMsg(null);
    try {
      await fn();
    } catch (e) {
      setMsg({ ok: false, text: errMsg(e) });
    } finally {
      setBusy("");
    }
  }

  const save = () => run("save", async () => {
    onChange(await api.patch<TrainingSurveyAdmin>(`/training-surveys/${s.id}`, { status, note }));
    setMsg({ ok: true, text: "Đã lưu." });
  });
  const resend = () => run("resend", async () => {
    onChange(await api.post<TrainingSurveyAdmin>(`/training-surveys/${s.id}/resend`));
    setMsg({ ok: true, text: "Đã gửi khảo sát về hộp thư đào tạo." });
  });
  const remove = () => {
    if (!confirm(`Xoá vĩnh viễn khảo sát của ${s.company_name}? Không thể hoàn tác.`)) return;
    run("delete", async () => {
      await api.del(`/training-surveys/${s.id}`);
      onChange(null, s.id);
    });
  };
  const utm = [s.utm_source, s.utm_medium, s.utm_campaign].filter(Boolean).join(" · ");
  const sec = (t: string) => <h3 style={{ margin: "18px 0 8px", fontSize: 14 }}>{t}</h3>;

  return (
    <Dialog
      open
      wide
      title={s.company_name}
      onClose={() => onChange(null)}
      footer={
        <>
          {canDelete ? <button className="adm-btn danger" style={{ marginRight: "auto" }} onClick={remove} disabled={!!busy}><Icon name="trash" size={14} /> Xoá</button> : null}
          <button className="adm-btn" onClick={() => onChange(null)}>Đóng</button>
          <button className="adm-btn primary" onClick={save} disabled={!canEdit || !!busy || (status === s.status && note === s.note)}>{busy === "save" ? "Đang lưu…" : "Lưu"}</button>
        </>
      }
    >
      {msg ? <div className={msg.ok ? "adm-alert ok" : "adm-alert"}>{msg.text}</div> : null}
      <dl className="adm-dl">
        <div><dt>Người liên hệ</dt><dd>{s.contact_name}</dd></div>
        <div><dt>Email</dt><dd><a href={`mailto:${s.email}`} style={{ color: "var(--brand-600)" }}>{s.email}</a></dd></div>
        <div><dt>Điện thoại</dt><dd>{s.phone ? <a href={`tel:${s.phone}`}>{s.phone}</a> : "—"}</dd></div>
        <div><dt>Ngành nghề</dt><dd>{s.industry || "—"}</dd></div>
        <div><dt>Nguồn</dt><dd>{s.source || "—"}{utm ? ` (${utm})` : ""}</dd></div>
        <div><dt>Nhận lúc</dt><dd>{fmtDateTime(s.created_at)}</dd></div>
        <div>
          <dt>Email đào tạo</dt>
          <dd style={{ display: "flex", gap: 8, alignItems: "center", flexWrap: "wrap" }}>
            {s.email_sent_at ? <span className="adm-badge s-active">Đã gửi {fmtDateTime(s.email_sent_at)}</span> : <span className="adm-badge s-rejected">Chưa gửi</span>}
            <button className="adm-btn sm" onClick={resend} disabled={!canEdit || !!busy}><Icon name="refresh" size={13} /> {busy === "resend" ? "Đang gửi…" : s.email_sent_at ? "Gửi lại" : "Gửi ngay"}</button>
          </dd>
        </div>
        <div><dt>Bản sao cho khách</dt><dd>{s.receipt_sent_at ? `Đã gửi ${fmtDateTime(s.receipt_sent_at)}` : "Chưa gửi"}</dd></div>
      </dl>

      {sec("Hiện trạng & công việc cần AI hỗ trợ")}
      <dl className="adm-dl">
        <div><dt>Hiện trạng dùng AI</dt><dd>{s.ai_usage || "—"}</dd></div>
      </dl>
      {a.tasks?.length ? (
        <div className="adm-table-wrap" style={{ marginTop: 10 }}>
          <table className="adm-table">
            <thead><tr><th>Công việc</th><th>Mức độ cần</th></tr></thead>
            <tbody>
              {[...a.tasks].sort((x, y) => y.level - x.level).map((t) => (
                <tr key={t.task}>
                  <td>{t.task}{t.industry ? <span className="adm-badge s-new" style={{ marginLeft: 6 }}>ngành</span> : null}</td>
                  <td><b>{t.level_name}</b> <span className="sub">({t.level}/5)</span></td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : <p className="sub">Không chọn mức độ cho công việc nào.</p>}
      <div className="adm-field" style={{ marginTop: 10 }}>
        <span className="lbl">Bài toán / công việc tốn thời gian nhất</span>
        <div className="job-intro">{a.pain || "—"}</div>
      </div>

      {sec("Đối tượng & kỳ vọng")}
      <dl className="adm-dl">
        <div><dt>Học viên</dt><dd>{join(a.departments)}</dd></div>
        <div><dt>Số học viên</dt><dd>{fmtNum(s.learners)}</dd></div>
        <div><dt>Hình thức học</dt><dd>{s.mode || "—"}</dd></div>
        <div><dt>Kết quả mong muốn</dt><dd>{join(a.goals)}</dd></div>
        <div><dt>Rào cản</dt><dd>{join(a.barriers)}</dd></div>
        {a.extra_note ? <div><dt>Ghi chú thêm</dt><dd style={{ whiteSpace: "pre-wrap" }}>{a.extra_note}</dd></div> : null}
      </dl>

      {sec("Tổ chức")}
      <dl className="adm-dl">
        <div><dt>Tổng số giờ</dt><dd>{a.hours ?? "—"}</dd></div>
        <div><dt>Số buổi</dt><dd>{a.sessions ?? "—"}</dd></div>
        <div><dt>Bắt đầu mong muốn</dt><dd>{a.start_date ? fmtDate(a.start_date) : "—"}</dd></div>
        <div><dt>Địa điểm</dt><dd>{a.place || "—"}</dd></div>
        {a.opinion ? <div><dt>Ý kiến khác</dt><dd style={{ whiteSpace: "pre-wrap" }}>{a.opinion}</dd></div> : null}
      </dl>

      {sec("Xử lý")}
      <Field label="Trạng thái xử lý" htmlFor="ts-status">
        <select id="ts-status" className="adm-input" value={status} onChange={(e) => setStatus(e.target.value)}>
          {Object.entries(statuses).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
        </select>
      </Field>
      <Field label="Ghi chú nội bộ" htmlFor="ts-note">
        <textarea id="ts-note" className="adm-input" value={note} onChange={(e) => setNote(e.target.value)} maxLength={5000} placeholder="Đã gọi, lịch hẹn, phương án đề xuất…" />
      </Field>
    </Dialog>
  );
}
