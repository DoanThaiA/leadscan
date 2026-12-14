"use client";

import { useCallback, useEffect, useState } from "react";

import { CoverImageField } from "@/components/admin/CoverImageField";
import { Dialog, Field, Icon, Skeleton } from "@/components/admin/ui";
import { api, errMsg, qs } from "@/lib/admin/api";
import { fmtDateTime, fmtNum, fromNow } from "@/lib/admin/format";
import {
  TLC_LABEL_FIELDS, TLC_STATUS_CLASS, type TlcAdminClass, type TlcAgendaItem, type TlcCard, type TlcCardSection, type TlcContent, type TlcEnrollment,
} from "@/lib/tlc";

interface Meta {
  statuses: Record<string, string>;
  site_url: string;
}

interface Resp {
  total: number;
  items: TlcEnrollment[];
  counts: Record<string, number>;
}

const PAGE_SIZE = 50;

/** Lớp AI cho Tập đoàn TLC: các lớp (nội dung trang tlc.leadscan.net, số ghế, mở/đóng) + danh sách ghi danh */
export default function TlcAdmin({ can }: { can: (p: string) => boolean }) {
  const [meta, setMeta] = useState<Meta | null>(null);
  const [classes, setClasses] = useState<TlcAdminClass[] | null>(null);
  const [error, setError] = useState("");
  const [editing, setEditing] = useState<TlcAdminClass | "new" | null>(null);
  const [classId, setClassId] = useState<number | null>(null);
  const [reload, setReload] = useState(0);

  const loadClasses = useCallback(() => {
    api.get<{ items: TlcAdminClass[] }>("/tlc/classes").then((d) => setClasses(d.items), (e) => setError(errMsg(e)));
  }, []);

  useEffect(() => {
    api.get<Meta>("/tlc/meta").then(setMeta, (e) => setError(errMsg(e)));
    loadClasses();
  }, [loadClasses]);

  const site = meta?.site_url ?? "https://tlc.leadscan.net";
  const statuses = meta?.statuses ?? {};

  return (
    <>
      {error ? <div className="adm-alert" style={{ marginBottom: 16 }}>{error}</div> : null}
      <p style={{ margin: "0 0 12px", color: "var(--muted)" }}>
        Trang ghi danh tại <a href={site} target="_blank" rel="noopener" style={{ color: "var(--brand-600)" }}>{site.replace(/^https?:\/\//, "")}</a> — mỗi lớp một
        trang, trang chủ mở lớp đầu tiên. Lượt <b>Đã huỷ</b> trả lại ghế.
      </p>
      <div className="adm-grid" style={{ gridTemplateColumns: "repeat(auto-fill, minmax(260px, 1fr))", marginBottom: 16 }}>
        {!classes ? [1, 2].map((i) => <section key={i} className="adm-card adm-stat"><Skeleton h={70} /></section>) : classes.map((c) => (
          <section key={c.id} className="adm-card adm-stat" style={{ display: "grid", gap: 8 }}>
            <div style={{ display: "flex", justifyContent: "space-between", gap: 8, alignItems: "baseline" }}>
              <small>{c.content.eyebrow || c.slug}</small>
              {c.is_open ? <span className="adm-badge s-active">Đang mở</span> : <span className="adm-badge s-suspended">Đã đóng</span>}
            </div>
            <div style={{ font: "700 18px/1.3 var(--head)", color: "var(--ink)" }}>{c.content.title}</div>
            <div>
              <b style={{ display: "inline", fontSize: 24 }}>{fmtNum(c.taken)}</b><span> / {fmtNum(c.capacity)} ghế đã ghi danh</span>
              <div style={{ height: 6, background: "var(--line)", borderRadius: 3, marginTop: 6, overflow: "hidden" }}>
                <div style={{ height: "100%", width: `${Math.min(100, Math.round((c.taken / Math.max(1, c.capacity)) * 100))}%`, background: "var(--brand)" }} />
              </div>
            </div>
            <div style={{ display: "flex", gap: 6, flexWrap: "wrap" }}>
              <button className="adm-btn sm" onClick={() => setClassId(c.id)}>Xem ghi danh</button>
              {can("training.edit") ? <button className="adm-btn sm" onClick={() => setEditing(c)}><Icon name="edit" size={13} /> Sửa trang</button> : null}
              <a className="adm-btn sm" href={`${site}/${c.slug}`} target="_blank" rel="noopener"><Icon name="external" size={13} /> Mở</a>
            </div>
          </section>
        ))}
      </div>
      {can("training.edit") && classes?.length ? (
        <div style={{ marginBottom: 16 }}>
          <button className="adm-btn" onClick={() => setEditing("new")}><Icon name="plus" size={14} /> Thêm lớp</button>
        </div>
      ) : null}

      <EnrollmentsView
        key={reload}
        classes={classes ?? []}
        classId={classId}
        setClassId={setClassId}
        statuses={statuses}
        can={can}
        onChanged={loadClasses}
      />

      {editing ? (
        <ClassEditor
          initial={editing === "new" ? null : editing}
          template={classes?.[0] ?? null}
          canDelete={can("training.delete")}
          onClose={() => setEditing(null)}
          onSaved={() => { setEditing(null); loadClasses(); setReload((n) => n + 1); }}
        />
      ) : null}
    </>
  );
}

function EnrollmentsView({
  classes, classId, setClassId, statuses, can, onChanged,
}: {
  classes: TlcAdminClass[];
  classId: number | null;
  setClassId: (id: number | null) => void;
  statuses: Record<string, string>;
  can: (p: string) => boolean;
  onChanged: () => void;
}) {
  const [status, setStatus] = useState("");
  const [search, setSearch] = useState("");
  const [q, setQ] = useState("");
  const [page, setPage] = useState(1);
  const [d, setD] = useState<Resp | null>(null);
  const [error, setError] = useState("");
  const [open, setOpen] = useState<TlcEnrollment | null>(null);

  useEffect(() => {
    const t = setTimeout(() => { setQ(search.trim()); setPage(1); }, 300);
    return () => clearTimeout(t);
  }, [search]);
  useEffect(() => setPage(1), [classId]);

  const load = useCallback(() => {
    api.get<Resp>("/tlc/enrollments" + qs({ class_id: classId ?? undefined, status, q, page, page_size: PAGE_SIZE })).then(setD, (e) => setError(errMsg(e)));
  }, [classId, status, q, page]);

  useEffect(() => {
    setD(null);
    load();
  }, [load]);

  function changed(e: TlcEnrollment | null, refresh?: boolean) {
    setOpen(e);
    if (refresh || e) {
      load();
      onChanged();
    }
  }

  const all = d ? Object.values(d.counts).reduce((a, b) => a + b, 0) : null;
  const pages = d ? Math.max(1, Math.ceil(d.total / PAGE_SIZE)) : 1;
  const csv = "/api/admin/tlc/enrollments.csv" + qs({ class_id: classId ?? undefined, status, q });

  return (
    <>
      {error ? <div className="adm-alert" style={{ marginBottom: 16 }}>{error}</div> : null}
      <section className="adm-card">
        <div className="adm-tabs">
          <button className={classId === null ? "on" : undefined} onClick={() => setClassId(null)}>Tất cả lớp</button>
          {classes.map((c) => (
            <button key={c.id} className={classId === c.id ? "on" : undefined} onClick={() => setClassId(c.id)}>{c.content.title}</button>
          ))}
        </div>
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
            <input className="adm-input" type="search" placeholder="Tìm theo họ tên, phòng ban…" value={search} onChange={(e) => setSearch(e.target.value)} aria-label="Tìm ghi danh" />
          </div>
          <a className="adm-btn" href={csv}><Icon name="download" size={14} /> Tải CSV</a>
        </div>
        {!d ? (
          <div className="bd" style={{ display: "grid", gap: 12 }}>{[1, 2, 3, 4].map((i) => <Skeleton key={i} h={36} />)}</div>
        ) : !d.items.length ? (
          <div className="adm-empty">{q || status || classId ? "Không có lượt ghi danh nào khớp bộ lọc." : "Chưa có ai ghi danh."}</div>
        ) : (
          <div className="adm-table-wrap">
            <table className="adm-table">
              <thead><tr><th>Họ và tên</th><th>Phòng ban</th><th>Lớp</th><th>Trạng thái</th><th>Ghi danh lúc</th></tr></thead>
              <tbody>
                {d.items.map((e) => (
                  <tr key={e.id} className="link" onClick={() => setOpen(e)}>
                    <td>
                      <button type="button" className="name" style={{ background: "none", border: 0, padding: 0, font: "inherit", cursor: "pointer", textAlign: "left" }} onClick={(ev) => { ev.stopPropagation(); setOpen(e); }}>{e.full_name}</button>
                      {e.note ? <div className="sub">{e.note.slice(0, 80)}</div> : null}
                    </td>
                    <td>{e.department}</td>
                    <td>{e.class_title}</td>
                    <td><span className={`adm-badge ${TLC_STATUS_CLASS[e.status] ?? ""}`}>{statuses[e.status] ?? e.status}</span></td>
                    <td style={{ whiteSpace: "nowrap" }} title={fmtDateTime(e.created_at)}>{fromNow(e.created_at)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
        {d && d.total > 0 ? (
          <div className="adm-pager">
            <span>{fmtNum(d.total)} lượt ghi danh{pages > 1 ? ` · trang ${page}/${pages}` : ""}</span>
            {pages > 1 ? (
              <div>
                <button className="adm-btn sm" disabled={page <= 1} onClick={() => setPage(page - 1)}>← Trước</button>
                <button className="adm-btn sm" disabled={page >= pages} onClick={() => setPage(page + 1)}>Sau →</button>
              </div>
            ) : null}
          </div>
        ) : null}
      </section>
      {open ? <EnrollDialog key={open.id} e={open} statuses={statuses} canEdit={can("training.edit")} canDelete={can("training.delete")} onChange={changed} /> : null}
    </>
  );
}

function EnrollDialog({
  e, statuses, canEdit, canDelete, onChange,
}: {
  e: TlcEnrollment;
  statuses: Record<string, string>;
  canEdit: boolean;
  canDelete: boolean;
  onChange: (e: TlcEnrollment | null, refresh?: boolean) => void;
}) {
  const [status, setStatus] = useState(e.status);
  const [note, setNote] = useState(e.note);
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState<{ ok: boolean; text: string } | null>(null);

  async function save() {
    setBusy(true);
    setMsg(null);
    try {
      onChange(await api.patch<TlcEnrollment>(`/tlc/enrollments/${e.id}`, { status, note }));
      setMsg({ ok: true, text: "Đã lưu." });
    } catch (err) {
      setMsg({ ok: false, text: errMsg(err) });
    } finally {
      setBusy(false);
    }
  }

  async function remove() {
    if (!confirm(`Xoá vĩnh viễn lượt ghi danh của ${e.full_name}? Không thể hoàn tác. (Muốn trả ghế mà vẫn giữ lịch sử thì chọn trạng thái "Đã huỷ".)`)) return;
    setBusy(true);
    try {
      await api.del(`/tlc/enrollments/${e.id}`);
      onChange(null, true);
    } catch (err) {
      setMsg({ ok: false, text: errMsg(err) });
      setBusy(false);
    }
  }

  return (
    <Dialog
      open
      title={e.full_name}
      onClose={() => onChange(null)}
      footer={
        <>
          {canDelete ? <button className="adm-btn danger" style={{ marginRight: "auto" }} onClick={remove} disabled={busy}><Icon name="trash" size={14} /> Xoá</button> : null}
          <button className="adm-btn" onClick={() => onChange(null)}>Đóng</button>
          <button className="adm-btn primary" onClick={save} disabled={!canEdit || busy || (status === e.status && note === e.note)}>{busy ? "Đang lưu…" : "Lưu"}</button>
        </>
      }
    >
      {msg ? <div className={msg.ok ? "adm-alert ok" : "adm-alert"}>{msg.text}</div> : null}
      <dl className="adm-dl">
        <div><dt>Phòng ban</dt><dd>{e.department}</dd></div>
        <div><dt>Lớp</dt><dd>{e.class_title}</dd></div>
        <div><dt>Ghi danh lúc</dt><dd>{fmtDateTime(e.created_at)}</dd></div>
      </dl>
      <Field label="Trạng thái" htmlFor="tlc-status">
        <select id="tlc-status" className="adm-input" value={status} onChange={(ev) => setStatus(ev.target.value)} disabled={!canEdit}>
          {Object.entries(statuses).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
        </select>
      </Field>
      <Field label="Ghi chú nội bộ" htmlFor="tlc-note">
        <textarea id="tlc-note" className="adm-input" value={note} onChange={(ev) => setNote(ev.target.value)} maxLength={5000} disabled={!canEdit} placeholder="Đổi lớp, xin vắng, số điện thoại…" />
      </Field>
    </Dialog>
  );
}

// ------------------------------------------------------------------ sửa nội dung trang của lớp

type Draft = { slug: string; sort: number; capacity: number; is_open: boolean; content: TlcContent };

function ClassEditor({
  initial, template, canDelete, onClose, onSaved,
}: {
  initial: TlcAdminClass | null;
  template: TlcAdminClass | null;
  canDelete: boolean;
  onClose: () => void;
  onSaved: () => void;
}) {
  const [d, setD] = useState<Draft>(() => {
    if (initial) return { slug: initial.slug, sort: initial.sort, capacity: initial.capacity, is_open: initial.is_open, content: structuredClone(initial.content) };
    const content = structuredClone(template!.content);
    content.title = "Lớp mới";
    return { slug: "", sort: (template?.sort ?? 0) + 10, capacity: template?.capacity ?? 30, is_open: false, content };
  });
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState("");

  const c = d.content;
  const setC = (patch: Partial<TlcContent>) => setD((x) => ({ ...x, content: { ...x.content, ...patch } }));
  const txt = (k: keyof TlcContent) => ({
    value: c[k] as string,
    onChange: (e: { target: { value: string } }) => setC({ [k]: e.target.value } as Partial<TlcContent>),
  });

  async function save() {
    setBusy(true);
    setErr("");
    try {
      if (initial) await api.put(`/tlc/classes/${initial.id}`, d);
      else await api.post("/tlc/classes", d);
      onSaved();
    } catch (e) {
      setErr(errMsg(e));
      setBusy(false);
    }
  }

  async function remove() {
    if (!initial || !confirm(`Xoá lớp "${initial.content.title}"? Chỉ xoá được lớp chưa có ai ghi danh.`)) return;
    setBusy(true);
    try {
      await api.del(`/tlc/classes/${initial.id}`);
      onSaved();
    } catch (e) {
      setErr(errMsg(e));
      setBusy(false);
    }
  }

  return (
    <Dialog
      open
      wide
      title={initial ? `Sửa trang: ${initial.content.title}` : "Thêm lớp"}
      onClose={onClose}
      footer={
        <>
          {initial && canDelete ? <button className="adm-btn danger" style={{ marginRight: "auto" }} onClick={remove} disabled={busy}><Icon name="trash" size={14} /> Xoá lớp</button> : null}
          <button className="adm-btn" onClick={onClose}>Huỷ</button>
          <button className="adm-btn primary" onClick={save} disabled={busy || !d.slug || !c.title.trim()}>{busy ? "Đang lưu…" : "Lưu"}</button>
        </>
      }
    >
      {err ? <div className="adm-alert">{err}</div> : null}
      <h3 style={H3}>Cài đặt lớp</h3>
      <div className="adm-form">
        <Field label="Đường dẫn (tlc.leadscan.net/…)" htmlFor="tc-slug">
          <input id="tc-slug" className="adm-input" value={d.slug} placeholder="van-hanh" onChange={(e) => setD({ ...d, slug: e.target.value.toLowerCase().replace(/[^a-z0-9-]/g, "") })} />
        </Field>
        <Field label="Tổng số ghế" htmlFor="tc-cap">
          <input id="tc-cap" className="adm-input" type="number" min={1} max={5000} value={d.capacity} onChange={(e) => setD({ ...d, capacity: Number(e.target.value) || 1 })} />
        </Field>
        <Field label="Thứ tự (nhỏ trước, lớp đầu tiên là trang chủ)" htmlFor="tc-sort">
          <input id="tc-sort" className="adm-input" type="number" min={0} max={1000} value={d.sort} onChange={(e) => setD({ ...d, sort: Number(e.target.value) || 0 })} />
        </Field>
        <div className="adm-field">
          <span className="lbl">Ghi danh</span>
          <label style={{ display: "flex", gap: 8, alignItems: "center", height: 36 }}>
            <input type="checkbox" checked={d.is_open} onChange={(e) => setD({ ...d, is_open: e.target.checked })} /> Đang mở ghi danh
          </label>
        </div>
      </div>

      <h3 style={H3}>Phần đầu trang và form</h3>
      <div className="adm-form">
        <div className="full">
          <CoverImageField
            value={c.partner_logo}
            onChange={(url) => setC({ partner_logo: url })}
            endpoint="/articles/covers"
            id="tc-logo"
            label="Logo đối tác đầu trang (hiện: Logo × LeadScan)"
            hint="PNG / WebP nền trắng hoặc trong suốt, ảnh ngang. Để trống = chỉ hiện logo LeadScan."
            placeholder="Hoặc dán đường dẫn: /tlc/tlc-logo.png hoặc https://…"
          />
        </div>
        <Field label="Tên đối tác (chữ thay cho logo)" htmlFor="tc-pname"><input id="tc-pname" className="adm-input" {...txt("partner_name")} /></Field>
        <Field label="Dòng chữ trên thanh đầu trang" htmlFor="tc-program"><input id="tc-program" className="adm-input" {...txt("program")} /></Field>
        <Field label="Nhãn nhỏ (vd Lớp 1 · Khối…)" htmlFor="tc-eyebrow"><input id="tc-eyebrow" className="adm-input" {...txt("eyebrow")} /></Field>
        <Field label="Tên lớp" htmlFor="tc-title"><input id="tc-title" className="adm-input" {...txt("title")} /></Field>
        <Field label="Giới thiệu" full htmlFor="tc-intro"><textarea id="tc-intro" className="adm-input" {...txt("intro")} /></Field>
        <Field label="Thời lượng" htmlFor="tc-dur"><input id="tc-dur" className="adm-input" {...txt("duration")} /></Field>
        <Field label="Thời gian" htmlFor="tc-sch"><input id="tc-sch" className="adm-input" {...txt("schedule")} placeholder="Thứ Bảy 10/01/2027 · 08:30–12:30" /></Field>
        <Field label="Địa điểm" htmlFor="tc-loc"><input id="tc-loc" className="adm-input" {...txt("location")} /></Field>
        <Field label="Hạn ghi danh" htmlFor="tc-dl"><input id="tc-dl" className="adm-input" {...txt("deadline")} /></Field>
        <Field label="Liên hệ (tên đầu mối · SĐT/Zalo)" full htmlFor="tc-ct"><input id="tc-ct" className="adm-input" {...txt("contact")} /></Field>
        <Field label="Phòng ban trong form (mỗi dòng 1 phòng ban)" full htmlFor="tc-dp">
          <textarea id="tc-dp" className="adm-input" rows={6} value={c.departments.join("\n")} onChange={(e) => setC({ departments: e.target.value.split("\n") })} onBlur={() => setC({ departments: c.departments.map((x) => x.trim()).filter(Boolean) })} />
        </Field>
        <Field label="Tiêu đề form" htmlFor="tc-ft"><input id="tc-ft" className="adm-input" {...txt("form_title")} /></Field>
        <Field label="Nút gửi" htmlFor="tc-sl"><input id="tc-sl" className="adm-input" {...txt("submit_label")} /></Field>
        <Field label="Tiêu đề khi ghi danh xong" htmlFor="tc-st"><input id="tc-st" className="adm-input" {...txt("success_title")} /></Field>
        <Field label="Lời nhắn khi ghi danh xong" htmlFor="tc-sx"><input id="tc-sx" className="adm-input" {...txt("success_text")} /></Field>
        <Field label="Lời nhắn khi lớp đủ ghế / đóng" full htmlFor="tc-fx"><input id="tc-fx" className="adm-input" {...txt("full_text")} /></Field>
      </div>

      <CardsEditor title="Mục Đối tượng" s={c.audience} onChange={(s) => setC({ audience: s })} />
      <AgendaEditor s={c.agenda} onChange={(s) => setC({ agenda: s })} />
      <CardsEditor title="Mục Kết quả (thẻ đánh số)" s={c.outcomes} onChange={(s) => setC({ outcomes: s })} />
      <CardsEditor title="Mục Hỏi đáp" s={c.faq} onChange={(s) => setC({ faq: s })} />

      <h3 style={H3}>Nhãn và chữ nhỏ trên trang</h3>
      <p style={{ margin: "0 0 10px", fontSize: 13, color: "var(--muted)" }}>
        Chữ trong ngoặc nhọn được thay khi hiện: {"{left}"} = ghế còn trống, {"{cap}"} = tổng số ghế, {"{taken}"} = đã ghi danh, {"{title}"} = tên lớp.
      </p>
      <div className="adm-form">
        {TLC_LABEL_FIELDS.map((f) => (
          <Field key={f.key} label={f.hint ? `${f.label} — ${f.hint}` : f.label} htmlFor={`tc-l-${f.key}`}>
            <input
              id={`tc-l-${f.key}`}
              className="adm-input"
              value={c.labels[f.key]}
              onChange={(e) => setC({ labels: { ...c.labels, [f.key]: e.target.value } })}
            />
          </Field>
        ))}
      </div>

      <h3 style={H3}>Dải kêu gọi và chân trang</h3>
      <div className="adm-form">
        <Field label="Tiêu đề dải kêu gọi" full htmlFor="tc-cta"><input id="tc-cta" className="adm-input" {...txt("cta_title")} /></Field>
        <Field label="Dòng phụ (sau số ghế trống)" htmlFor="tc-ctx"><input id="tc-ctx" className="adm-input" {...txt("cta_text")} /></Field>
        <Field label="Nút" htmlFor="tc-ctb"><input id="tc-ctb" className="adm-input" {...txt("cta_button")} /></Field>
        <Field label="Chữ ở chân trang" full htmlFor="tc-fo"><input id="tc-fo" className="adm-input" {...txt("footer_text")} /></Field>
      </div>
    </Dialog>
  );
}

const H3 = { margin: "18px 0 10px", fontSize: 15, color: "var(--ink)" } as const;
const ROW = { border: "1px solid var(--line)", borderRadius: 8, padding: 10, display: "grid", gap: 8 } as const;

function move<T>(list: T[], i: number, by: number): T[] {
  const j = i + by;
  if (j < 0 || j >= list.length) return list;
  const out = [...list];
  [out[i], out[j]] = [out[j], out[i]];
  return out;
}

function RowTools({ i, n, onMove, onRemove }: { i: number; n: number; onMove: (by: number) => void; onRemove: () => void }) {
  return (
    <div style={{ display: "flex", gap: 4 }}>
      <button type="button" className="adm-btn sm" disabled={i === 0} onClick={() => onMove(-1)} aria-label="Lên">↑</button>
      <button type="button" className="adm-btn sm" disabled={i === n - 1} onClick={() => onMove(1)} aria-label="Xuống">↓</button>
      <button type="button" className="adm-btn sm danger" onClick={onRemove} aria-label="Xoá dòng"><Icon name="trash" size={12} /></button>
    </div>
  );
}

type Head = { label: string; title: string; lead: string };

function SectionHead({ s, onChange }: { s: Head; onChange: (p: Partial<Head>) => void }) {
  return (
    <div className="adm-form" style={{ marginBottom: 10 }}>
      <Field label="Nhãn nhỏ"><input className="adm-input" value={s.label} onChange={(e) => onChange({ label: e.target.value })} /></Field>
      <Field label="Tiêu đề"><input className="adm-input" value={s.title} onChange={(e) => onChange({ title: e.target.value })} /></Field>
      <Field label="Dòng mô tả" full><input className="adm-input" value={s.lead} onChange={(e) => onChange({ lead: e.target.value })} /></Field>
    </div>
  );
}

function CardsEditor({ title, s, onChange }: { title: string; s: TlcCardSection; onChange: (s: TlcCardSection) => void }) {
  const setItems = (items: TlcCard[]) => onChange({ ...s, items });
  return (
    <>
      <h3 style={H3}>{title}</h3>
      <SectionHead s={s} onChange={(p) => onChange({ ...s, ...p })} />
      <div style={{ display: "grid", gap: 8 }}>
        {s.items.map((it, i) => (
          <div key={i} style={ROW}>
            <div style={{ display: "flex", gap: 8 }}>
              <input className="adm-input" value={it.title} placeholder="Tiêu đề thẻ" onChange={(e) => setItems(s.items.map((x, j) => (j === i ? { ...x, title: e.target.value } : x)))} />
              <RowTools i={i} n={s.items.length} onMove={(by) => setItems(move(s.items, i, by))} onRemove={() => setItems(s.items.filter((_, j) => j !== i))} />
            </div>
            <textarea className="adm-input" style={{ minHeight: 56 }} value={it.text} placeholder="Nội dung" onChange={(e) => setItems(s.items.map((x, j) => (j === i ? { ...x, text: e.target.value } : x)))} />
          </div>
        ))}
        <div><button type="button" className="adm-btn sm" onClick={() => setItems([...s.items, { title: "", text: "" }])}><Icon name="plus" size={12} /> Thêm thẻ</button></div>
      </div>
    </>
  );
}

function AgendaEditor({ s, onChange }: { s: TlcContent["agenda"]; onChange: (s: TlcContent["agenda"]) => void }) {
  const setItems = (items: TlcAgendaItem[]) => onChange({ ...s, items });
  const upd = (i: number, p: Partial<TlcAgendaItem>) => setItems(s.items.map((x, j) => (j === i ? { ...x, ...p } : x)));
  return (
    <>
      <h3 style={H3}>Mục Chương trình (lịch học)</h3>
      <SectionHead s={s} onChange={(p) => onChange({ ...s, ...p })} />
      <div style={{ display: "grid", gap: 8 }}>
        {s.items.map((it, i) => (
          <div key={i} style={ROW}>
            <div style={{ display: "flex", gap: 8, alignItems: "center", flexWrap: "wrap" }}>
              <input className="adm-input" style={{ width: 80 }} value={it.time} placeholder="08:30" onChange={(e) => upd(i, { time: e.target.value })} aria-label="Giờ" />
              <input className="adm-input" style={{ width: 70 }} value={it.duration} placeholder="15'" onChange={(e) => upd(i, { duration: e.target.value })} aria-label="Thời lượng" />
              <input className="adm-input" style={{ flex: "1 1 200px", width: "auto" }} value={it.title} placeholder="Tiêu đề" onChange={(e) => upd(i, { title: e.target.value })} aria-label="Tiêu đề" />
              <label style={{ display: "flex", gap: 4, alignItems: "center", fontSize: 13, whiteSpace: "nowrap" }}>
                <input type="checkbox" checked={it.is_break} onChange={(e) => upd(i, { is_break: e.target.checked })} /> Giải lao
              </label>
              <RowTools i={i} n={s.items.length} onMove={(by) => setItems(move(s.items, i, by))} onRemove={() => setItems(s.items.filter((_, j) => j !== i))} />
            </div>
            {!it.is_break ? <textarea className="adm-input" style={{ minHeight: 48 }} value={it.text} placeholder="Nội dung" onChange={(e) => upd(i, { text: e.target.value })} /> : null}
          </div>
        ))}
        <div><button type="button" className="adm-btn sm" onClick={() => setItems([...s.items, { time: "", duration: "", title: "", text: "", is_break: false }])}><Icon name="plus" size={12} /> Thêm mục</button></div>
      </div>
    </>
  );
}
