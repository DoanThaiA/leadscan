"use client";

import { type FormEvent, useCallback, useEffect, useState } from "react";

import { useAdmin } from "@/components/admin/AdminContext";
import { CoverImageField } from "@/components/admin/CoverImageField";
import ResourcesNav from "@/components/admin/resources/ResourcesNav";
import { Dialog, Field, Icon, initials, Skeleton } from "@/components/admin/ui";
import { api, errFields, errMsg } from "@/lib/admin/api";
import type { PersonAdmin } from "@/lib/resources-admin";

const EMPTY = { name: "", slug: "", title: "", company_name: "", photo: "", bio: "", linkedin: "" };

type Draft = typeof EMPTY & { id?: number };

/** Diễn giả / tác giả: mỗi người có trang /tai-nguyen/dien-gia/… gom mọi tài liệu của họ */
export default function ResourcePeoplePage() {
  const { can } = useAdmin();
  const [items, setItems] = useState<PersonAdmin[] | null>(null);
  const [error, setError] = useState("");
  const [open, setOpen] = useState<Draft | null>(null);

  const load = useCallback(() => api.get<{ items: PersonAdmin[] }>("/resource-people").then((x) => setItems(x.items), (e) => setError(errMsg(e))), []);
  useEffect(() => {
    document.title = "Diễn giả · Thư viện tài nguyên";
    load();
  }, [load]);

  async function remove(p: PersonAdmin) {
    if (!confirm(`Xoá “${p.name}”?${p.count ? ` Người này sẽ bị gỡ khỏi ${p.count} tài liệu.` : ""}`)) return;
    try {
      await api.del(`/resource-people/${p.id}`);
      load();
    } catch (e) {
      alert(errMsg(e));
    }
  }

  return (
    <>
      <div className="adm-head">
        <div><h1>Thư viện tài nguyên</h1><p>Người xuất hiện trong tài liệu: diễn giả webinar, khách mời phỏng vấn, tác giả báo cáo.</p></div>
        {can("resources.edit") ? <button className="adm-btn primary" onClick={() => setOpen({ ...EMPTY })}><Icon name="plus" size={14} /> Thêm diễn giả</button> : null}
      </div>
      <ResourcesNav />
      {error ? <div className="adm-alert" style={{ marginBottom: 16 }}>{error}</div> : null}
      <section className="adm-card">
        {!items ? <div className="bd"><Skeleton h={120} /></div> : !items.length ? <div className="adm-empty">Chưa có diễn giả nào.</div> : (
          <div className="adm-table-wrap">
            <table className="adm-table">
              <thead><tr><th>Diễn giả</th><th>Doanh nghiệp</th><th>Tài liệu</th><th /></tr></thead>
              <tbody>
                {items.map((p) => (
                  <tr key={p.id}>
                    <td>
                      <div style={{ display: "flex", gap: 10, alignItems: "center" }}>
                        {/* eslint-disable-next-line @next/next/no-img-element */}
                        {p.photo ? <img src={p.photo} alt="" style={{ width: 36, height: 36, borderRadius: "50%", objectFit: "cover" }} /> : <span className="adm-avatar">{initials(p.name)}</span>}
                        <div>
                          {p.count ? <a className="name" href={`/tai-nguyen/dien-gia/${p.slug}`} target="_blank" rel="noopener">{p.name}</a> : <span className="name">{p.name}</span>}
                          <div className="sub">{p.title || "—"}</div>
                        </div>
                      </div>
                    </td>
                    <td>{p.company_name || "—"}</td>
                    <td>{p.count}</td>
                    <td style={{ whiteSpace: "nowrap", textAlign: "right" }}>
                      {can("resources.edit") ? (
                        <>
                          <button className="adm-btn sm ghost" onClick={() => setOpen({ ...p })}><Icon name="edit" size={13} /> Sửa</button>
                          <button className="adm-btn sm ghost danger" onClick={() => remove(p)} aria-label={`Xoá ${p.name}`}><Icon name="trash" size={13} /></button>
                        </>
                      ) : null}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>
      {open ? <PersonDialog draft={open} onClose={() => setOpen(null)} onSaved={() => { setOpen(null); load(); }} /> : null}
    </>
  );
}

function PersonDialog({ draft, onClose, onSaved }: { draft: Draft; onClose: () => void; onSaved: () => void }) {
  const [v, setV] = useState(draft);
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [msg, setMsg] = useState("");
  const [busy, setBusy] = useState(false);
  const set = (k: keyof typeof EMPTY) => (e: { target: { value: string } }) => setV((s) => ({ ...s, [k]: e.target.value }));

  async function save(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    setMsg("");
    try {
      const body = Object.fromEntries(Object.keys(EMPTY).map((k) => [k, v[k as keyof typeof EMPTY]]));
      if (v.id) await api.put(`/resource-people/${v.id}`, body);
      else await api.post("/resource-people", body);
      onSaved();
    } catch (err) {
      setMsg(errMsg(err));
      setErrors(errFields(err));
      setBusy(false);
    }
  }

  const input = (k: keyof typeof EMPTY, label: string, max: number, placeholder = "") => (
    <Field label={label} htmlFor={`p-${k}`} error={errors[k]}>
      <input id={`p-${k}`} className="adm-input" value={v[k]} onChange={set(k)} maxLength={max} placeholder={placeholder} />
    </Field>
  );

  return (
    <Dialog open wide title={v.id ? `Sửa “${draft.name}”` : "Thêm diễn giả"} onClose={onClose}
      footer={<><button className="adm-btn" onClick={onClose}>Huỷ</button><button className="adm-btn primary" type="submit" form="person-form" disabled={busy}>{busy ? "Đang lưu…" : "Lưu"}</button></>}>
      <form id="person-form" onSubmit={save} className="adm-form" noValidate>
        {msg ? <div className="adm-alert full">{msg}</div> : null}
        {input("name", "Họ tên *", 120)}
        {v.id ? null : input("slug", "Đường dẫn (tuỳ chọn)", 120, "Để trống = tự tạo từ tên")}
        {input("title", "Chức danh", 160, "VD: Giám đốc mua hàng")}
        {input("company_name", "Doanh nghiệp", 200)}
        {input("linkedin", "LinkedIn", 300, "https://www.linkedin.com/in/…")}
        <CoverImageField id="p-photo" endpoint="/resources/covers" label="Ảnh chân dung" value={v.photo} error={errors.photo}
          onChange={(photo) => setV((s) => ({ ...s, photo }))} hint="Ảnh vuông, rõ mặt" placeholder="Hoặc dán đường dẫn ảnh https://…" />
        <Field label="Giới thiệu" htmlFor="p-bio" error={errors.bio} full>
          <textarea id="p-bio" className="adm-input" value={v.bio} onChange={set("bio")} maxLength={4000} placeholder="Kinh nghiệm, lĩnh vực — dòng trống = đoạn mới" />
        </Field>
      </form>
    </Dialog>
  );
}
