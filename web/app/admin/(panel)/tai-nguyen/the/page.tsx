"use client";

import { type FormEvent, useCallback, useEffect, useState } from "react";

import { useAdmin } from "@/components/admin/AdminContext";
import ResourcesNav from "@/components/admin/resources/ResourcesNav";
import { Dialog, Field, Icon, Skeleton } from "@/components/admin/ui";
import { api, errFields, errMsg } from "@/lib/admin/api";
import { TAG_KIND, type TagAdmin } from "@/lib/resources-admin";

const EMPTY = { kind: "skill", name: "", slug: "", description: "", is_topic: false, opp_industry: "", sort_order: 0, is_active: true };

type Draft = typeof EMPTY & { id?: number; opp_industry_guess?: string[] };

/** Thẻ phân loại tài liệu: kỹ năng (bộ lọc + trang chủ đề), ngành, chương trình (series webinar / phỏng vấn) */
export default function ResourceTagsPage() {
  const { can } = useAdmin();
  const [items, setItems] = useState<TagAdmin[] | null>(null);
  const [error, setError] = useState("");
  const [open, setOpen] = useState<Draft | null>(null);
  const [industries, setIndustries] = useState<string[]>([]); // ngành cơ hội (/co-hoi) để gắn với thẻ ngành

  const load = useCallback(() => api.get<{ items: TagAdmin[]; opp_industries: string[] }>("/resource-tags").then((x) => {
    setItems(x.items);
    setIndustries(x.opp_industries);
  }, (e) => setError(errMsg(e))), []);
  useEffect(() => {
    document.title = "Thẻ & chủ đề · Thư viện tài nguyên";
    load();
  }, [load]);

  async function remove(t: TagAdmin) {
    if (!confirm(`Xoá thẻ “${t.name}”?${t.count ? ` Thẻ sẽ bị gỡ khỏi ${t.count} tài liệu.` : ""}`)) return;
    try {
      await api.del(`/resource-tags/${t.id}`);
      load();
    } catch (e) {
      alert(errMsg(e));
    }
  }

  return (
    <>
      <div className="adm-head">
        <div><h1>Thư viện tài nguyên</h1><p>Thẻ kỹ năng đánh dấu “Chủ đề” có trang riêng <code>/tai-nguyen/chu-de/…</code> và hiện ở mục “Bài học theo chủ đề”.</p></div>
        {can("resources.edit") ? <button className="adm-btn primary" onClick={() => setOpen({ ...EMPTY })}><Icon name="plus" size={14} /> Thêm thẻ</button> : null}
      </div>
      <ResourcesNav />
      {error ? <div className="adm-alert" style={{ marginBottom: 16 }}>{error}</div> : null}
      {!items ? <Skeleton h={200} /> : Object.entries(TAG_KIND).map(([kind, label]) => {
        const rows = items.filter((t) => t.kind === kind);
        return (
          <section key={kind} className="adm-card" style={{ marginBottom: 16 }}>
            <div className="hd"><h2>{label} <span className="muted">({rows.length})</span></h2></div>
            {!rows.length ? <div className="adm-empty">Chưa có thẻ.</div> : (
              <div className="adm-table-wrap">
                <table className="adm-table">
                  <thead><tr><th>Tên</th><th>Đường dẫn</th>{kind === "industry" ? <th>Ngành cơ hội</th> : null}<th>Tài liệu</th><th>Thứ tự</th><th /></tr></thead>
                  <tbody>
                    {rows.map((t) => (
                      <tr key={t.id}>
                        <td>
                          <span className="name">{t.name}</span>
                          {t.is_topic ? <span className="adm-badge s-active" style={{ marginLeft: 6 }}>Chủ đề</span> : null}
                          {!t.is_active ? <span className="adm-badge s-suspended" style={{ marginLeft: 6 }}>Đang tắt</span> : null}
                          {t.description ? <div className="sub">{t.description}</div> : null}
                        </td>
                        <td className="mono">{t.is_topic ? <a href={`/tai-nguyen/chu-de/${t.slug}`} target="_blank" rel="noopener">{t.slug}</a> : t.slug}</td>
                        {kind === "industry" ? (
                          <td>{t.opp_industry || (t.opp_industry_guess.length ? <span className="muted">{t.opp_industry_guess.join(", ")} (tự đoán)</span> : <span className="muted">—</span>)}</td>
                        ) : null}
                        <td>{t.count}</td>
                        <td>{t.sort_order}</td>
                        <td style={{ whiteSpace: "nowrap", textAlign: "right" }}>
                          {can("resources.edit") ? (
                            <>
                              <button className="adm-btn sm ghost" onClick={() => setOpen({ ...t })}><Icon name="edit" size={13} /> Sửa</button>
                              <button className="adm-btn sm ghost danger" onClick={() => remove(t)} aria-label={`Xoá ${t.name}`}><Icon name="trash" size={13} /></button>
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
        );
      })}
      {open ? <TagDialog industries={industries} draft={open} onClose={() => setOpen(null)} onSaved={() => { setOpen(null); load(); }} /> : null}
    </>
  );
}

function TagDialog({ draft, industries, onClose, onSaved }: { draft: Draft; industries: string[]; onClose: () => void; onSaved: () => void }) {
  const [v, setV] = useState(draft);
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [msg, setMsg] = useState("");
  const [busy, setBusy] = useState(false);
  const set = <K extends keyof Draft>(k: K, val: Draft[K]) => setV((s) => ({ ...s, [k]: val }));

  async function save(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    setMsg("");
    try {
      const body = { kind: v.kind, name: v.name, slug: v.slug, description: v.description, is_topic: v.kind === "skill" && v.is_topic,
        opp_industry: v.kind === "industry" ? v.opp_industry : "", sort_order: v.sort_order, is_active: v.is_active };
      if (v.id) await api.put(`/resource-tags/${v.id}`, body);
      else await api.post("/resource-tags", body);
      onSaved();
    } catch (err) {
      setMsg(errMsg(err));
      setErrors(errFields(err));
      setBusy(false);
    }
  }

  return (
    <Dialog open title={v.id ? `Sửa thẻ “${draft.name}”` : "Thêm thẻ"} onClose={onClose}
      footer={<><button className="adm-btn" onClick={onClose}>Huỷ</button><button className="adm-btn primary" type="submit" form="tag-form" disabled={busy}>{busy ? "Đang lưu…" : "Lưu"}</button></>}>
      <form id="tag-form" onSubmit={save} className="adm-form" noValidate>
        {msg ? <div className="adm-alert full">{msg}</div> : null}
        <Field label="Loại" htmlFor="t-kind" error={errors.kind}>
          <select id="t-kind" className="adm-input" value={v.kind} onChange={(e) => set("kind", e.target.value)} disabled={!!v.id}>
            {Object.entries(TAG_KIND).map(([k, l]) => <option key={k} value={k}>{l}</option>)}
          </select>
        </Field>
        <Field label="Tên *" htmlFor="t-name" error={errors.name}>
          <input id="t-name" className="adm-input" value={v.name} onChange={(e) => set("name", e.target.value)} maxLength={100} placeholder="VD: Bán cho FDI" autoFocus />
        </Field>
        {!v.id ? (
          <Field label="Đường dẫn (tuỳ chọn)" htmlFor="t-slug" error={errors.slug} full>
            <input id="t-slug" className="adm-input" value={v.slug} onChange={(e) => set("slug", e.target.value)} maxLength={80} placeholder="Để trống = tự tạo từ tên (không đổi được sau khi tạo)" />
          </Field>
        ) : null}
        <Field label="Mô tả (trang chủ đề)" htmlFor="t-desc" error={errors.description} full>
          <input id="t-desc" className="adm-input" value={v.description} onChange={(e) => set("description", e.target.value)} maxLength={400} />
        </Field>
        {v.kind === "industry" ? (
          <Field label="Ngành cơ hội" htmlFor="t-ind" error={errors.opp_industry} full>
            <select id="t-ind" className="adm-input" value={v.opp_industry} onChange={(e) => set("opp_industry", e.target.value)}>
              <option value="">{draft.opp_industry_guess?.length ? `Tự đoán: ${draft.opp_industry_guess.join(", ")}` : "Tự đoán theo tên thẻ"}</option>
              {industries.map((x) => <option key={x} value={x}>{x}</option>)}
            </select>
            <div className="muted" style={{ fontSize: 12.5 }}>Tài liệu có thẻ này hiện mục “Cơ hội cùng ngành” với các cơ hội đang bán của ngành đó ở /co-hoi.</div>
          </Field>
        ) : null}
        <Field label="Thứ tự" htmlFor="t-order" error={errors.sort_order}>
          <input id="t-order" className="adm-input" type="number" min={0} max={9999} value={v.sort_order} onChange={(e) => set("sort_order", Number(e.target.value) || 0)} />
        </Field>
        <div className="adm-checks full">
          {v.kind === "skill" ? <label><input type="checkbox" checked={v.is_topic} onChange={(e) => set("is_topic", e.target.checked)} />Là chủ đề (có trang riêng)</label> : null}
          <label><input type="checkbox" checked={v.is_active} onChange={(e) => set("is_active", e.target.checked)} />Đang dùng</label>
        </div>
      </form>
    </Dialog>
  );
}
