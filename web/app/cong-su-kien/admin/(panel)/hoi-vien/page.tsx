"use client";

import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { type ChangeEvent, type FormEvent, type ReactNode, Suspense, useCallback, useEffect, useRef, useState } from "react";

import { useAdmin } from "@/components/admin/AdminContext";
import { Dialog, Field, Icon, Skeleton } from "@/components/admin/ui";
import { api, errFields, errMsg, qs } from "@/lib/admin/api";
import { fmtNum } from "@/lib/admin/format";

/** Hội viên CLB (cổng CEO 1989): danh sách, tìm kiếm, thêm / sửa / xoá, nhập từ file Excel. */

interface Member {
  id: number;
  stt: number | null;
  full_name: string;
  birth_date: string | null;
  phone: string;
  joined_on: string | null;
  sponsor: string;
  company: string;
  gift_address: string;
  website: string;
  position: string;
  industry: string;
  fee_year: number | null;
  fee_amount: number | null;
  note: string;
}

interface Resp {
  items: Member[];
  total: number;
  page: number;
  page_size: number;
  site_name: string;
  stats: { total: number; paid: number; fee_total: number; birthdays_this_month: number; month: number };
}

interface ImportResult {
  total: number;
  created: number;
  updated: number;
  unchanged: number;
  dry_run: boolean;
  warnings: { row: number; name: string; message: string }[];
}

const PAGE_SIZE = 50;
const SORTS: Record<string, string> = { stt: "Theo STT", name: "Theo tên", birthday: "Theo sinh nhật (tháng/ngày)", joined: "Mới gia nhập", newest: "Mới thêm" };

/** "1989-05-25" → "25/05/1989" (ngày thuần, không đổi múi giờ) */
const dmy = (d: string | null) => (d ? d.split("-").reverse().join("/") : "");
const vnd = (n: number | null) => (n ? n.toLocaleString("vi-VN") + "đ" : "");
const phoneFmt = (p: string) => (p.length === 10 ? `${p.slice(0, 4)} ${p.slice(4, 7)} ${p.slice(7)}` : p);
const siteHref = (w: string) => (/^https?:\/\//i.test(w) ? w : `https://${w.split(/[,\s]/)[0]}`);

function MemberList() {
  const { can } = useAdmin();
  const router = useRouter();
  const pathname = usePathname();
  const sp = useSearchParams();
  const q = sp.get("q") ?? "";
  const month = sp.get("thang") ?? "";
  const fee = sp.get("phi") ?? "";
  const sort = sp.get("sap_xep") ?? "stt";
  const page = Math.max(1, Number(sp.get("trang")) || 1);

  const [search, setSearch] = useState(q);
  const [d, setD] = useState<Resp | null>(null);
  const [error, setError] = useState("");
  const [editing, setEditing] = useState<Member | "new" | null>(null);
  const [viewing, setViewing] = useState<Member | null>(null);
  const [importing, setImporting] = useState(false);

  const setParams = useCallback(
    (next: Record<string, string | number | undefined>) => {
      const merged = { q, thang: month, phi: fee, sap_xep: sort === "stt" ? undefined : sort, trang: page > 1 ? page : undefined, ...next };
      router.replace(pathname + qs(merged), { scroll: false });
    },
    [q, month, fee, sort, page, router, pathname],
  );

  useEffect(() => {
    if (search.trim() === q) return;
    const t = setTimeout(() => setParams({ q: search.trim(), trang: undefined }), 300);
    return () => clearTimeout(t);
  }, [search, q, setParams]);

  const load = useCallback(() => {
    api
      .get<Resp>("/club-members" + qs({ q, birth_month: month, fee, sort, page, page_size: PAGE_SIZE }))
      .then((r) => { setD(r); setError(""); }, (e) => setError(errMsg(e)));
  }, [q, month, fee, sort, page]);

  useEffect(() => {
    document.title = "Hội viên CLB · Quản trị";
    load();
  }, [load]);

  async function remove(m: Member) {
    if (!confirm(`Xoá hội viên ${m.full_name}? Không thể hoàn tác.`)) return;
    try {
      await api.del(`/club-members/${m.id}`);
      setViewing(null);
      load();
    } catch (e) {
      alert(errMsg(e));
    }
  }

  const pages = d ? Math.max(1, Math.ceil(d.total / PAGE_SIZE)) : 1;
  const filtered = Boolean(q || month || fee);

  return (
    <>
      <div className="adm-head">
        <div>
          <h1>Hội viên CLB</h1>
          <p>Danh sách hội viên {d?.site_name ?? ""}: liên hệ, sinh nhật, đơn vị công tác và phí hội viên.</p>
        </div>
        {can("club_members.edit") ? (
          <div className="adm-actions">
            <button className="adm-btn" onClick={() => setImporting(true)}><Icon name="download" size={16} /> Nhập từ Excel</button>
            <button className="adm-btn primary" onClick={() => setEditing("new")}><Icon name="plus" size={16} /> Thêm hội viên</button>
          </div>
        ) : null}
      </div>

      {error ? <div className="adm-alert" style={{ marginBottom: 16 }}>{error}</div> : null}

      <div className="adm-grid cols-4" style={{ marginBottom: 16 }}>
        <div className="adm-card adm-stat"><small>Tổng hội viên</small><b>{d ? fmtNum(d.stats.total) : "…"}</b></div>
        <div className="adm-card adm-stat"><small>Đã đóng phí</small><b>{d ? fmtNum(d.stats.paid) : "…"}</b>{d ? <span>còn {fmtNum(d.stats.total - d.stats.paid)} chưa đóng</span> : null}</div>
        <div className="adm-card adm-stat"><small>Tổng phí đã thu</small><b>{d ? (d.stats.fee_total >= 1e6 ? `${fmtNum(Math.round(d.stats.fee_total / 1e5) / 10)} tr` : fmtNum(d.stats.fee_total)) : "…"}</b>{d ? <span>{fmtNum(d.stats.fee_total)} đồng</span> : null}</div>
        <button
          className="adm-card adm-stat hv-stat-btn"
          onClick={() => d && setParams({ thang: String(d.stats.month), sap_xep: "birthday", trang: undefined })}
          title="Xem hội viên sinh nhật tháng này"
        >
          <small>Sinh nhật tháng {d?.stats.month ?? ""}</small><b>{d ? fmtNum(d.stats.birthdays_this_month) : "…"}</b><span>Bấm để xem danh sách</span>
        </button>
      </div>

      <section className="adm-card">
        <div className="adm-toolbar" style={{ flexWrap: "wrap" }}>
          <div className="adm-search" style={{ flex: "1 1 280px" }}>
            <Icon name="search" />
            <input className="adm-input" type="search" placeholder="Tìm theo tên, SĐT, công ty, chức danh, ngành nghề, người bảo trợ…" value={search} onChange={(e) => setSearch(e.target.value)} aria-label="Tìm hội viên" />
          </div>
          <select className="adm-input" style={{ width: 170 }} value={month} onChange={(e) => setParams({ thang: e.target.value, trang: undefined })} aria-label="Lọc theo tháng sinh">
            <option value="">Mọi tháng sinh</option>
            {Array.from({ length: 12 }, (_, i) => <option key={i + 1} value={i + 1}>Sinh tháng {i + 1}</option>)}
          </select>
          <select className="adm-input" style={{ width: 150 }} value={fee} onChange={(e) => setParams({ phi: e.target.value, trang: undefined })} aria-label="Lọc theo phí">
            <option value="">Mọi trạng thái phí</option>
            <option value="paid">Đã đóng phí</option>
            <option value="unpaid">Chưa đóng phí</option>
          </select>
          <select className="adm-input" style={{ width: 210 }} value={sort} onChange={(e) => setParams({ sap_xep: e.target.value === "stt" ? undefined : e.target.value, trang: undefined })} aria-label="Sắp xếp">
            {Object.entries(SORTS).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
          </select>
          {filtered ? <button className="adm-btn sm ghost" onClick={() => { setSearch(""); setParams({ q: "", thang: "", phi: "", trang: undefined }); }}>Xoá lọc</button> : null}
        </div>

        {!d ? (
          <div className="bd" style={{ display: "grid", gap: 12 }}>{[1, 2, 3, 4].map((i) => <Skeleton key={i} h={34} />)}</div>
        ) : !d.items.length ? (
          <div className="adm-empty">{filtered ? "Không có hội viên nào khớp bộ lọc." : "Chưa có hội viên nào — bấm “Nhập từ Excel” để nhập danh sách."}</div>
        ) : (
          <div className="adm-table-wrap">
            <table className="adm-table">
              <thead>
                <tr><th>STT</th><th>Hội viên</th><th>Ngày sinh</th><th>Liên hệ</th><th>Công ty · chức danh</th><th>Ngành nghề</th><th>Phí</th><th></th></tr>
              </thead>
              <tbody>
                {d.items.map((m) => (
                  <tr key={m.id} className="hv-row" onClick={() => setViewing(m)}>
                    <td className="muted">{m.stt ?? ""}</td>
                    <td>
                      <b>{m.full_name}</b>
                      {m.sponsor ? <div className="sub">Bảo trợ: {m.sponsor}</div> : null}
                      {m.joined_on ? <div className="sub">Gia nhập {dmy(m.joined_on)}</div> : null}
                    </td>
                    <td style={{ whiteSpace: "nowrap" }}>{dmy(m.birth_date) || <span className="muted">—</span>}</td>
                    <td style={{ whiteSpace: "nowrap" }}>
                      {m.phone ? <a href={`tel:${m.phone}`} onClick={(e) => e.stopPropagation()}>{phoneFmt(m.phone)}</a> : <span className="muted">—</span>}
                    </td>
                    <td style={{ maxWidth: 300 }}>
                      {m.company || <span className="muted">—</span>}
                      {m.position ? <div className="sub">{m.position}</div> : null}
                    </td>
                    <td style={{ maxWidth: 200 }}>{m.industry}</td>
                    <td style={{ whiteSpace: "nowrap" }}>
                      {m.fee_amount ? <span className="adm-badge s-active">{vnd(m.fee_amount)}</span> : <span className="adm-badge s-suspended">Chưa đóng</span>}
                      {m.fee_amount && m.fee_year ? <div className="sub">Năm {m.fee_year}</div> : null}
                    </td>
                    <td onClick={(e) => e.stopPropagation()}>
                      <div className="adm-actions" style={{ flexWrap: "nowrap" }}>
                        {can("club_members.edit") ? <button className="adm-btn sm" onClick={() => setEditing(m)} aria-label={`Sửa ${m.full_name}`}><Icon name="edit" size={14} /></button> : null}
                        {can("club_members.delete") ? <button className="adm-btn sm ghost danger" onClick={() => remove(m)} aria-label={`Xoá ${m.full_name}`}><Icon name="trash" size={14} /></button> : null}
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}

        {d && d.total > 0 ? (
          <div className="adm-pager">
            <span>{fmtNum((page - 1) * PAGE_SIZE + 1)}–{fmtNum(Math.min(page * PAGE_SIZE, d.total))} / {fmtNum(d.total)} hội viên</span>
            <div>
              <button className="adm-btn sm" disabled={page <= 1} onClick={() => setParams({ trang: page - 1 > 1 ? page - 1 : undefined })}>← Trước</button>
              <button className="adm-btn sm" disabled={page >= pages} onClick={() => setParams({ trang: page + 1 })}>Sau →</button>
            </div>
          </div>
        ) : null}
      </section>

      <MemberDetail
        member={viewing}
        onClose={() => setViewing(null)}
        onEdit={can("club_members.edit") ? (m) => { setViewing(null); setEditing(m); } : undefined}
        onDelete={can("club_members.delete") ? remove : undefined}
      />
      <MemberDialog member={editing} onClose={() => setEditing(null)} onDone={() => { setEditing(null); load(); }} />
      <ImportDialog open={importing} onClose={() => setImporting(false)} onDone={load} />
    </>
  );
}

function MemberDetail({ member: m, onClose, onEdit, onDelete }: { member: Member | null; onClose: () => void; onEdit?: (m: Member) => void; onDelete?: (m: Member) => void }) {
  const rows: [string, ReactNode][] = m
    ? [
        ["STT", m.stt ?? ""],
        ["Ngày sinh", dmy(m.birth_date)],
        ["Số điện thoại", m.phone ? <a href={`tel:${m.phone}`}>{phoneFmt(m.phone)}</a> : ""],
        ["Ngày gia nhập", dmy(m.joined_on)],
        ["Người bảo trợ", m.sponsor],
        ["Tổ chức / công ty", m.company],
        ["Website", m.website ? <a href={siteHref(m.website)} target="_blank" rel="noopener noreferrer">{m.website}</a> : ""],
        ["Vị trí / chức danh", m.position],
        ["Lĩnh vực ngành nghề", m.industry],
        ["Phí hội viên", m.fee_amount ? `${vnd(m.fee_amount)}${m.fee_year ? ` (năm ${m.fee_year})` : ""}` : "Chưa đóng"],
        ["Địa chỉ giao hoa sinh nhật", m.gift_address],
        ["Ghi chú", m.note],
      ]
    : [];
  return (
    <Dialog
      open={m !== null}
      title={m?.full_name ?? ""}
      onClose={onClose}
      footer={
        m ? (
          <>
            {onDelete ? <button className="adm-btn ghost danger" onClick={() => onDelete(m)} style={{ marginRight: "auto" }}><Icon name="trash" size={14} /> Xoá</button> : null}
            <button className="adm-btn" onClick={onClose}>Đóng</button>
            {onEdit ? <button className="adm-btn primary" onClick={() => onEdit(m)}><Icon name="edit" size={14} /> Sửa</button> : null}
          </>
        ) : null
      }
    >
      <dl className="hv-dl">
        {rows.map(([k, v]) => (
          <div key={k}><dt>{k}</dt><dd style={{ whiteSpace: "pre-wrap" }}>{v === "" || v === null ? <span className="muted">—</span> : v}</dd></div>
        ))}
      </dl>
    </Dialog>
  );
}

const money = (s: FormDataEntryValue | null) => {
  const v = String(s ?? "").replace(/\D/g, "");
  return v ? Number(v) : null;
};

function MemberDialog({ member, onClose, onDone }: { member: Member | "new" | null; onClose: () => void; onDone: () => void }) {
  const m = member && member !== "new" ? member : null;
  const [msg, setMsg] = useState("");
  const [fields, setFields] = useState<Record<string, string>>({});
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    setMsg("");
    setFields({});
  }, [member]);

  async function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const f = new FormData(e.currentTarget);
    const s = (k: string) => String(f.get(k) ?? "").trim();
    const body = {
      stt: money(f.get("stt")),
      full_name: s("full_name"),
      birth_date: s("birth_date") || null,
      phone: s("phone"),
      joined_on: s("joined_on") || null,
      sponsor: s("sponsor"),
      company: s("company"),
      gift_address: s("gift_address"),
      website: s("website"),
      position: s("position"),
      industry: s("industry"),
      fee_year: money(f.get("fee_year")),
      fee_amount: money(f.get("fee_amount")),
      note: s("note"),
    };
    setBusy(true);
    setMsg("");
    try {
      if (m) await api.put(`/club-members/${m.id}`, body);
      else await api.post("/club-members", body);
      onDone();
    } catch (err) {
      const fs = errFields(err);
      setMsg(fs._ || errMsg(err));
      setFields(fs);
    } finally {
      setBusy(false);
    }
  }

  return (
    <Dialog open={member !== null} title={m ? `Sửa hội viên ${m.full_name}` : "Thêm hội viên"} onClose={onClose} wide>
      {member !== null ? (
        <form key={m?.id ?? "new"} onSubmit={submit} className="adm-form">
          {msg ? <div className="adm-alert full">{msg}</div> : null}
          <Field label="Họ và tên *" htmlFor="hv-name" error={fields.full_name}>
            <input id="hv-name" className="adm-input" name="full_name" required minLength={2} maxLength={150} defaultValue={m?.full_name} autoFocus />
          </Field>
          <Field label="STT" htmlFor="hv-stt" error={fields.stt}>
            <input id="hv-stt" className="adm-input" name="stt" inputMode="numeric" defaultValue={m?.stt ?? ""} />
          </Field>
          <Field label="Ngày sinh" htmlFor="hv-dob" error={fields.birth_date}>
            <input id="hv-dob" className="adm-input" type="date" name="birth_date" defaultValue={m?.birth_date ?? ""} />
          </Field>
          <Field label="Số điện thoại" htmlFor="hv-phone" error={fields.phone}>
            <input id="hv-phone" className="adm-input" name="phone" inputMode="tel" maxLength={20} defaultValue={m?.phone} placeholder="0912 345 678" />
          </Field>
          <Field label="Ngày gia nhập" htmlFor="hv-join" error={fields.joined_on}>
            <input id="hv-join" className="adm-input" type="date" name="joined_on" defaultValue={m?.joined_on ?? ""} />
          </Field>
          <Field label="Người bảo trợ" htmlFor="hv-sponsor" error={fields.sponsor}>
            <input id="hv-sponsor" className="adm-input" name="sponsor" maxLength={150} defaultValue={m?.sponsor} />
          </Field>
          <Field label="Tổ chức / công ty đang làm việc" htmlFor="hv-company" error={fields.company}>
            <input id="hv-company" className="adm-input" name="company" maxLength={255} defaultValue={m?.company} />
          </Field>
          <Field label="Website tổ chức / công ty" htmlFor="hv-web" error={fields.website}>
            <input id="hv-web" className="adm-input" name="website" maxLength={255} defaultValue={m?.website} placeholder="congty.vn" />
          </Field>
          <Field label="Vị trí / chức danh hiện tại" htmlFor="hv-pos" error={fields.position}>
            <input id="hv-pos" className="adm-input" name="position" maxLength={200} defaultValue={m?.position} />
          </Field>
          <Field label="Lĩnh vực ngành nghề" htmlFor="hv-ind" error={fields.industry}>
            <input id="hv-ind" className="adm-input" name="industry" maxLength={200} defaultValue={m?.industry} />
          </Field>
          <Field label="Phí đã đóng (đ) — trống = chưa đóng" htmlFor="hv-fee" error={fields.fee_amount}>
            <input id="hv-fee" className="adm-input" name="fee_amount" inputMode="numeric" defaultValue={m?.fee_amount ? m.fee_amount.toLocaleString("vi-VN") : ""} placeholder="2.000.000" />
          </Field>
          <Field label="Năm đóng phí" htmlFor="hv-feey" error={fields.fee_year}>
            <input id="hv-feey" className="adm-input" name="fee_year" inputMode="numeric" maxLength={4} defaultValue={m?.fee_year ?? new Date().getFullYear()} />
          </Field>
          <Field label="Địa chỉ giao hoa tặng sinh nhật" htmlFor="hv-addr" error={fields.gift_address} full>
            <textarea id="hv-addr" className="adm-input" name="gift_address" maxLength={2000} rows={2} defaultValue={m?.gift_address} style={{ height: "auto", padding: "8px 10px" }} />
          </Field>
          <Field label="Ghi chú" htmlFor="hv-note" error={fields.note} full>
            <textarea id="hv-note" className="adm-input" name="note" maxLength={2000} rows={2} defaultValue={m?.note} style={{ height: "auto", padding: "8px 10px" }} />
          </Field>
          <div className="adm-actions full">
            <button type="button" className="adm-btn" onClick={onClose}>Huỷ</button>
            <button className="adm-btn primary" disabled={busy}>{busy ? "Đang lưu…" : m ? "Lưu thay đổi" : "Thêm hội viên"}</button>
          </div>
        </form>
      ) : null}
    </Dialog>
  );
}

function ImportDialog({ open, onClose, onDone }: { open: boolean; onClose: () => void; onDone: () => void }) {
  const [file, setFile] = useState<{ name: string; content: string } | null>(null);
  const [res, setRes] = useState<ImportResult | null>(null);
  const [msg, setMsg] = useState("");
  const [busy, setBusy] = useState(false);
  const input = useRef<HTMLInputElement>(null);

  useEffect(() => {
    if (!open) {
      setFile(null);
      setRes(null);
      setMsg("");
      if (input.current) input.current.value = "";
    }
  }, [open]);

  async function send(content: string, name: string, dry_run: boolean) {
    setBusy(true);
    setMsg("");
    try {
      const r = await api.post<ImportResult>("/club-members/import", { file_name: name, content, dry_run });
      setRes(r);
      if (!dry_run) onDone();
    } catch (e) {
      setMsg(errFields(e).file_name || errMsg(e));
      setRes(null);
    } finally {
      setBusy(false);
    }
  }

  function pick(e: ChangeEvent<HTMLInputElement>) {
    const f = e.target.files?.[0];
    setRes(null);
    if (!f) return setFile(null);
    if (f.size > 5 * 1024 * 1024) {
      setMsg("File tối đa 5 MB.");
      return setFile(null);
    }
    const reader = new FileReader();
    reader.onload = () => {
      const content = String(reader.result);
      setFile({ name: f.name, content });
      send(content, f.name, true); // xem trước ngay khi chọn file
    };
    reader.readAsDataURL(f);
  }

  const done = res && !res.dry_run;
  return (
    <Dialog
      open={open}
      title="Nhập hội viên từ Excel"
      onClose={onClose}
      footer={
        <>
          <button className="adm-btn" onClick={onClose}>{done ? "Đóng" : "Huỷ"}</button>
          {!done ? (
            <button className="adm-btn primary" disabled={!file || !res || busy} onClick={() => file && send(file.content, file.name, false)}>
              {busy ? "Đang xử lý…" : res ? `Nhập ${fmtNum(res.total)} hội viên` : "Nhập"}
            </button>
          ) : null}
        </>
      }
    >
      <div style={{ display: "grid", gap: 12 }}>
        <p className="muted" style={{ margin: 0 }}>
          File .xlsx có dòng tiêu đề gồm các cột như mẫu “DANH SÁCH HỘI VIÊN”: Họ và tên, Ngày sinh, Số điện thoại, Ngày gia nhập,
          Người bảo trợ, Công ty, Địa chỉ giao hoa, Website, Chức danh, Ngành nghề, Đóng phí. Nhập lại nhiều lần không bị trùng:
          hội viên trùng SĐT (hoặc trùng họ tên + ngày sinh) được cập nhật; ô trống trong file không xoá dữ liệu đang có.
        </p>
        <input ref={input} type="file" accept=".xlsx,application/vnd.openxmlformats-officedocument.spreadsheetml.sheet" onChange={pick} disabled={busy} aria-label="Chọn file Excel" />
        {msg ? <div className="adm-alert">{msg}</div> : null}
        {busy && !res ? <Skeleton h={60} /> : null}
        {res ? (
          <div className={done ? "adm-alert ok" : "adm-card"} style={{ padding: 12 }}>
            <b>{done ? "Đã nhập xong" : "Xem trước"}: {fmtNum(res.total)} hội viên trong file</b>
            <div>Thêm mới <b>{res.created}</b> · cập nhật <b>{res.updated}</b> · không đổi <b>{res.unchanged}</b></div>
            {res.warnings.length ? (
              <details style={{ marginTop: 8 }} open={res.warnings.length <= 5}>
                <summary>{res.warnings.length} dòng cần xem lại</summary>
                <ul style={{ margin: "6px 0 0", paddingLeft: 18 }}>
                  {res.warnings.map((w, i) => <li key={i}>Dòng {w.row} ({w.name}): {w.message}</li>)}
                </ul>
              </details>
            ) : null}
          </div>
        ) : null}
      </div>
    </Dialog>
  );
}

export default function ClubMembersPage() {
  return (
    <Suspense>
      <MemberList />
    </Suspense>
  );
}
