"use client";

import { useCallback, useEffect, useState } from "react";

import { useAdmin } from "@/components/admin/AdminContext";
import TlcAdmin from "@/components/admin/TlcAdmin";
import TrainingSurveys from "@/components/admin/TrainingSurveys";
import { Dialog, Field, Icon, Skeleton } from "@/components/admin/ui";
import { api, errMsg, qs } from "@/lib/admin/api";
import { fmtDateTime, fmtNum, fromNow } from "@/lib/admin/format";
import { REQUEST_STATUS_CLASS, type TrainingMeta, type TrainingRequestAdmin } from "@/lib/training";
import { SURVEY_PATH } from "@/lib/training-survey";

interface Resp {
  total: number;
  items: TrainingRequestAdmin[];
  counts: Record<string, number>;
}

const PAGE_SIZE = 20;

type View = "dang-ky" | "khao-sat" | "tlc";

/** Đào tạo: đăng ký nhu cầu (form /dao-tao-ai-doanh-nghiep) + khảo sát nhu cầu (/khao-sat-dao-tao-ai) + ghi danh lớp TLC (tlc.leadscan.net) */
export default function TrainingAdminPage() {
  const { can } = useAdmin();
  const [meta, setMeta] = useState<TrainingMeta | null>(null);
  const [view, setView] = useState<View | null>(null);

  useEffect(() => {
    document.title = "Đào tạo · Quản trị LeadScan";
    const tab = new URLSearchParams(location.search).get("tab");
    setView(tab === "khao-sat" || tab === "tlc" ? tab : "dang-ky");
    api.get<TrainingMeta>("/training-requests/meta").then(setMeta, () => {});
  }, []);

  function switchTo(v: View) {
    setView(v);
    const u = new URL(location.href);
    u.searchParams.delete("id");
    if (v !== "dang-ky") u.searchParams.set("tab", v);
    else u.searchParams.delete("tab");
    history.replaceState(null, "", u);
  }

  return (
    <>
      <div className="adm-head">
        <div>
          <h1>Đào tạo</h1>
          <p>
            Đăng ký từ trang <a href="/dao-tao-ai-doanh-nghiep" target="_blank" rel="noopener" style={{ color: "var(--brand-600)" }}>Đào tạo AI doanh nghiệp</a> và
            khảo sát gửi khách qua link <a href={SURVEY_PATH} target="_blank" rel="noopener" style={{ color: "var(--brand-600)" }}>{SURVEY_PATH}</a>.
            Mỗi lượt gửi đồng thời được email về hộp thư đào tạo{meta?.inbox ? <> (<b>{meta.inbox}</b>)</> : null} và gửi xác nhận cho khách. Chương trình trên trang lấy từ{" "}
            <a href="/admin/bai-viet" style={{ color: "var(--brand-600)" }}>bài viết danh mục Đào tạo</a>.
          </p>
        </div>
        <CopySurveyLink />
      </div>
      {meta && (!meta.mail_ready || !meta.inbox) ? (
        <div className="adm-alert" style={{ marginBottom: 16 }}>
          {!meta.mail_ready
            ? <>Chưa cấu hình gửi email (Resend/SMTP) — đăng ký / khảo sát vẫn được lưu tại đây nhưng <b>chưa gửi được về hộp thư</b> và khách chưa nhận thư xác nhận.</>
            : <>Chưa có email nhận đăng ký. Đặt <code>LEADSCAN_TRAINING_EMAIL</code> (hoặc <code>LEADSCAN_NOTIFY_EMAIL</code>) trên máy chủ.</>}
        </div>
      ) : null}
      <div className="adm-tabs" role="tablist" style={{ padding: 0, marginBottom: 16 }}>
        <button role="tab" aria-selected={view === "dang-ky"} className={view === "dang-ky" ? "on" : undefined} onClick={() => switchTo("dang-ky")}>Đăng ký đào tạo</button>
        <button role="tab" aria-selected={view === "khao-sat"} className={view === "khao-sat" ? "on" : undefined} onClick={() => switchTo("khao-sat")}>Khảo sát nhu cầu</button>
        <button role="tab" aria-selected={view === "tlc"} className={view === "tlc" ? "on" : undefined} onClick={() => switchTo("tlc")}>Lớp AI TLC</button>
      </div>
      {view === "dang-ky" ? <RequestsView statuses={meta?.statuses ?? {}} can={can} /> : null}
      {view === "khao-sat" ? <TrainingSurveys statuses={meta?.statuses ?? {}} can={can} /> : null}
      {view === "tlc" ? <TlcAdmin can={can} /> : null}
    </>
  );
}

function CopySurveyLink() {
  const [ok, setOk] = useState(false);
  return (
    <button
      className="adm-btn"
      onClick={() => navigator.clipboard.writeText(location.origin + SURVEY_PATH).then(() => { setOk(true); setTimeout(() => setOk(false), 2000); })}
    >
      <Icon name="copy" size={14} /> {ok ? "Đã sao chép link" : "Sao chép link khảo sát"}
    </button>
  );
}

/** Đăng ký nhu cầu đào tạo gửi từ /dao-tao-ai-doanh-nghiep */
function RequestsView({ statuses, can }: { statuses: Record<string, string>; can: (p: string) => boolean }) {
  const [status, setStatus] = useState("");
  const [search, setSearch] = useState("");
  const [q, setQ] = useState("");
  const [page, setPage] = useState(1);
  const [d, setD] = useState<Resp | null>(null);
  const [error, setError] = useState("");
  const [open, setOpen] = useState<TrainingRequestAdmin | null>(null);

  // ?id= mở thẳng đăng ký (link trong email báo về hộp thư đào tạo)
  useEffect(() => {
    const id = new URLSearchParams(location.search).get("id");
    if (id) api.get<TrainingRequestAdmin>(`/training-requests/${id}`).then(setOpen, (e) => setError(errMsg(e)));
  }, []);

  useEffect(() => {
    const t = setTimeout(() => { setQ(search.trim()); setPage(1); }, 300);
    return () => clearTimeout(t);
  }, [search]);

  const load = useCallback(() => {
    api.get<Resp>("/training-requests" + qs({ status, q, page, page_size: PAGE_SIZE })).then(setD, (e) => setError(errMsg(e)));
  }, [status, q, page]);

  useEffect(() => {
    setD(null);
    load();
  }, [load]);

  function changed(t: TrainingRequestAdmin | null, removedId?: number) {
    setOpen(t);
    if (t) setD((cur) => (cur ? { ...cur, items: cur.items.map((x) => (x.id === t.id ? t : x)) } : cur));
    if (removedId || t) load();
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
            <input className="adm-input" type="search" placeholder="Tìm theo doanh nghiệp, người liên hệ, email, SĐT…" value={search} onChange={(e) => setSearch(e.target.value)} aria-label="Tìm đăng ký" />
          </div>
        </div>
        {!d ? (
          <div className="bd" style={{ display: "grid", gap: 12 }}>{[1, 2, 3, 4].map((i) => <Skeleton key={i} h={36} />)}</div>
        ) : !d.items.length ? (
          <div className="adm-empty">{q || status ? "Không có đăng ký nào khớp bộ lọc." : "Chưa có đăng ký đào tạo nào."}</div>
        ) : (
          <div className="adm-table-wrap">
            <table className="adm-table">
              <thead><tr><th>Doanh nghiệp</th><th>Liên hệ</th><th>Phương án</th><th>Trạng thái</th><th>Email</th><th>Nhận lúc</th></tr></thead>
              <tbody>
                {d.items.map((t) => (
                  <tr key={t.id} className="link" onClick={() => setOpen(t)}>
                    <td>
                      <button type="button" className="name" style={{ background: "none", border: 0, padding: 0, font: "inherit", cursor: "pointer", textAlign: "left" }} onClick={(e) => { e.stopPropagation(); setOpen(t); }}>{t.company_name}</button>
                      <div className="sub">{t.departments.length ? t.departments.join(", ") : "—"}</div>
                    </td>
                    <td>{t.contact_name}<div className="sub">{[t.phone, t.email].filter(Boolean).join(" · ")}</div></td>
                    <td>{t.plan_name || (t.needs_consultation ? "Cần tư vấn" : "—")}</td>
                    <td><span className={`adm-badge ${REQUEST_STATUS_CLASS[t.status] ?? ""}`}>{statuses[t.status] ?? t.status}</span></td>
                    <td>{t.email_sent_at ? <span className="adm-badge s-active">Đã gửi</span> : <span className="adm-badge s-rejected">Chưa gửi</span>}</td>
                    <td style={{ whiteSpace: "nowrap" }} title={fmtDateTime(t.created_at)}>{fromNow(t.created_at)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
        {d && d.total > 0 ? (
          <div className="adm-pager">
            <span>{fmtNum(d.total)} đăng ký{pages > 1 ? ` · trang ${page}/${pages}` : ""}</span>
            {pages > 1 ? (
              <div>
                <button className="adm-btn sm" disabled={page <= 1} onClick={() => setPage(page - 1)}>← Trước</button>
                <button className="adm-btn sm" disabled={page >= pages} onClick={() => setPage(page + 1)}>Sau →</button>
              </div>
            ) : null}
          </div>
        ) : null}
      </section>

      {open ? <RequestDialog key={open.id} t={open} statuses={statuses} canDelete={can("training.delete")} canEdit={can("training.edit")} onChange={changed} /> : null}
    </>
  );
}

function RequestDialog({
  t, statuses, canDelete, canEdit, onChange,
}: {
  t: TrainingRequestAdmin;
  statuses: Record<string, string>;
  canDelete: boolean;
  canEdit: boolean;
  onChange: (t: TrainingRequestAdmin | null, removedId?: number) => void;
}) {
  const [status, setStatus] = useState(t.status);
  const [note, setNote] = useState(t.note);
  const [busy, setBusy] = useState("");
  const [msg, setMsg] = useState<{ ok: boolean; text: string } | null>(null);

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
    onChange(await api.patch<TrainingRequestAdmin>(`/training-requests/${t.id}`, { status, note }));
    setMsg({ ok: true, text: "Đã lưu." });
  });
  const resend = () => run("resend", async () => {
    onChange(await api.post<TrainingRequestAdmin>(`/training-requests/${t.id}/resend`));
    setMsg({ ok: true, text: "Đã gửi đăng ký về hộp thư đào tạo." });
  });
  const remove = () => {
    if (!confirm(`Xoá vĩnh viễn đăng ký của ${t.company_name}? Không thể hoàn tác.`)) return;
    run("delete", async () => {
      await api.del(`/training-requests/${t.id}`);
      onChange(null, t.id);
    });
  };
  const utm = [t.utm_source, t.utm_medium, t.utm_campaign].filter(Boolean).join(" · ");

  return (
    <Dialog
      open
      title={t.company_name}
      onClose={() => onChange(null)}
      footer={
        <>
          {canDelete ? <button className="adm-btn danger" style={{ marginRight: "auto" }} onClick={remove} disabled={!!busy}><Icon name="trash" size={14} /> Xoá</button> : null}
          <button className="adm-btn" onClick={() => onChange(null)}>Đóng</button>
          <button className="adm-btn primary" onClick={save} disabled={!canEdit || !!busy || (status === t.status && note === t.note)}>{busy === "save" ? "Đang lưu…" : "Lưu"}</button>
        </>
      }
    >
      {msg ? <div className={msg.ok ? "adm-alert ok" : "adm-alert"}>{msg.text}</div> : null}
      <dl className="adm-dl">
        <div><dt>Người liên hệ</dt><dd>{t.contact_name}</dd></div>
        <div><dt>Điện thoại</dt><dd>{t.phone ? <a href={`tel:${t.phone}`}>{t.phone}</a> : "—"}</dd></div>
        <div><dt>Email</dt><dd>{t.email ? <a href={`mailto:${t.email}`} style={{ color: "var(--brand-600)" }}>{t.email}</a> : "—"}</dd></div>
        <div><dt>Phòng ban</dt><dd>{t.departments.length ? t.departments.join(", ") : "—"}</dd></div>
        <div><dt>Phương án</dt><dd>{t.plan_name || "—"}</dd></div>
        <div><dt>Cần tư vấn</dt><dd>{t.needs_consultation ? "Có — chưa xác định rõ nhu cầu" : "Không"}</dd></div>
        <div><dt>Nguồn</dt><dd>{t.source || "—"}{utm ? ` (${utm})` : ""}</dd></div>
        <div><dt>Nhận lúc</dt><dd>{fmtDateTime(t.created_at)}</dd></div>
        <div>
          <dt>Email đào tạo</dt>
          <dd style={{ display: "flex", gap: 8, alignItems: "center", flexWrap: "wrap" }}>
            {t.email_sent_at ? <span className="adm-badge s-active">Đã gửi {fmtDateTime(t.email_sent_at)}</span> : <span className="adm-badge s-rejected">Chưa gửi</span>}
            <button className="adm-btn sm" onClick={resend} disabled={!canEdit || !!busy}><Icon name="refresh" size={13} /> {busy === "resend" ? "Đang gửi…" : t.email_sent_at ? "Gửi lại" : "Gửi ngay"}</button>
          </dd>
        </div>
      </dl>
      {t.problem ? (
        <div className="adm-field">
          <span className="lbl">Vấn đề / nhu cầu</span>
          <div className="job-intro">{t.problem}</div>
        </div>
      ) : null}
      <Field label="Trạng thái xử lý" htmlFor="tr-status">
        <select id="tr-status" className="adm-input" value={status} onChange={(e) => setStatus(e.target.value)}>
          {Object.entries(statuses).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
        </select>
      </Field>
      <Field label="Ghi chú nội bộ" htmlFor="tr-note">
        <textarea id="tr-note" className="adm-input" value={note} onChange={(e) => setNote(e.target.value)} maxLength={5000} placeholder="Đã gọi, lịch hẹn, phương án đề xuất…" />
      </Field>
    </Dialog>
  );
}
