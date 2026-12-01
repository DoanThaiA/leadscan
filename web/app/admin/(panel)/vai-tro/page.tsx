"use client";

import Link from "next/link";
import { type FormEvent, useCallback, useEffect, useMemo, useState } from "react";

import { Dialog, Field, Icon, Skeleton } from "@/components/admin/ui";
import { api, errFields, errMsg } from "@/lib/admin/api";
import type { PermissionGroup, RoleRow, RolesResp } from "@/lib/admin/types";

export default function RolesPage() {
  const [data, setData] = useState<RolesResp | null>(null);
  const [error, setError] = useState("");
  const [editing, setEditing] = useState<{ role: RoleRow | null; copy?: RoleRow } | null>(null);

  const load = useCallback(() => api.get<RolesResp>("/roles").then(setData, (e) => setError(errMsg(e))), []);
  useEffect(() => {
    document.title = "Vai trò & quyền · Quản trị LeadScan";
    load();
  }, [load]);

  async function remove(r: RoleRow) {
    if (!confirm(`Xoá vai trò “${r.name}”? Không khôi phục được.`)) return;
    try {
      await api.del(`/roles/${r.id}`);
      load();
    } catch (e) {
      alert(errMsg(e));
    }
  }

  const total = data?.groups.reduce((n, g) => n + g.permissions.length, 0) ?? 0;

  return (
    <>
      <div className="adm-head">
        <div>
          <h1>Vai trò & quyền</h1>
          <p>Tạo vai trò, chọn từng quyền rồi gán cho nhân viên ở trang <Link href="/admin/nhan-vien" style={{ color: "var(--brand-600)" }}>Nhân viên</Link>. Đổi quyền có hiệu lực ngay. Quản trị viên luôn có mọi quyền; quản lý nhân viên và vai trò chỉ dành cho quản trị viên.</p>
        </div>
        <button className="adm-btn primary" disabled={!data} onClick={() => setEditing({ role: null })}><Icon name="plus" size={16} /> Tạo vai trò</button>
      </div>

      {error ? <div className="adm-alert" style={{ marginBottom: 16 }}>{error}</div> : null}

      <section className="adm-card">
        {!data ? (
          <div className="bd" style={{ display: "grid", gap: 12 }}>{[1, 2, 3].map((i) => <Skeleton key={i} h={22} />)}</div>
        ) : !data.items.length ? (
          <div className="adm-empty">Chưa có vai trò nào.</div>
        ) : (
          <div className="adm-table-wrap">
            <table className="adm-table">
              <thead><tr><th>Vai trò</th><th>Quyền</th><th>Nhân viên</th><th style={{ textAlign: "right" }}>Thao tác</th></tr></thead>
              <tbody>
                {data.items.map((r) => {
                  const areas = data.groups.filter((g) => g.permissions.some((p) => r.permissions.includes(p.key)));
                  return (
                    <tr key={r.id}>
                      <td><button type="button" className="name" style={{ background: "none", border: 0, padding: 0, font: "inherit", fontWeight: 600, cursor: "pointer", textAlign: "left" }} onClick={() => setEditing({ role: r })}>{r.name}</button><div className="sub">{r.description}</div></td>
                      <td style={{ maxWidth: 420 }}>{r.permissions.length}/{total} quyền<div className="sub">{areas.map((g) => g.label).join(", ") || "Chưa chọn quyền nào"}</div></td>
                      <td>{r.users}</td>
                      <td>
                        <div className="adm-actions">
                          <button className="adm-btn sm" onClick={() => setEditing({ role: r })}><Icon name="edit" size={14} /> Sửa</button>
                          <button className="adm-btn sm ghost" onClick={() => setEditing({ role: null, copy: r })}><Icon name="copy" size={14} /> Nhân bản</button>
                          <button className="adm-btn sm ghost danger" disabled={r.users > 0} title={r.users ? "Chuyển nhân viên sang vai trò khác trước khi xoá" : undefined} onClick={() => remove(r)} aria-label={`Xoá ${r.name}`}><Icon name="trash" size={14} /></button>
                        </div>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </section>

      {editing && data ? (
        <RoleDialog key={editing.role?.id ?? `new-${editing.copy?.id ?? 0}`} role={editing.role} copy={editing.copy} groups={data.groups} onClose={() => setEditing(null)} onSaved={() => { setEditing(null); load(); }} />
      ) : null}
    </>
  );
}

function RoleDialog({ role, copy, groups, onClose, onSaved }: { role: RoleRow | null; copy?: RoleRow; groups: PermissionGroup[]; onClose: () => void; onSaved: () => void }) {
  const [name, setName] = useState(role?.name ?? (copy ? `${copy.name} (bản sao)`.slice(0, 60) : ""));
  const [desc, setDesc] = useState(role?.description ?? copy?.description ?? "");
  const [on, setOn] = useState(() => new Set(role?.permissions ?? copy?.permissions ?? []));
  const [q, setQ] = useState("");
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState("");
  const [errors, setErrors] = useState<Record<string, string>>({});

  const all = useMemo(() => groups.flatMap((g) => g.permissions), [groups]);

  /** Bật quyền → bật luôn quyền kèm theo (sửa cần xem); tắt quyền → tắt các quyền phụ thuộc vào nó */
  function set(keys: string[], value: boolean) {
    setOn((cur) => {
      const next = new Set(cur);
      for (const k of keys) {
        if (value) {
          next.add(k);
          all.find((p) => p.key === k)?.implies.forEach((x) => next.add(x));
        } else {
          next.delete(k);
          all.filter((p) => p.implies.includes(k)).forEach((p) => next.delete(p.key));
        }
      }
      return next;
    });
  }

  async function save(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    setMsg("");
    setErrors({});
    const body = { name, description: desc, permissions: [...on] };
    try {
      if (role) await api.put(`/roles/${role.id}`, body);
      else await api.post("/roles", body);
      onSaved();
    } catch (err) {
      setMsg(errMsg(err));
      setErrors(errFields(err));
    } finally {
      setBusy(false);
    }
  }

  const needle = q.trim().toLowerCase();
  const shown = groups
    .map((g) => ({ ...g, list: !needle || g.label.toLowerCase().includes(needle) ? g.permissions : g.permissions.filter((p) => `${p.label} ${p.hint}`.toLowerCase().includes(needle)) }))
    .filter((g) => g.list.length);

  return (
    <Dialog
      open
      wide
      title={role ? `Sửa vai trò — ${role.name}` : "Tạo vai trò"}
      onClose={onClose}
      footer={
        <>
          <span className="muted" style={{ marginRight: "auto", alignSelf: "center" }}>Đã chọn {on.size}/{all.length} quyền</span>
          <button type="button" className="adm-btn" onClick={onClose}>Huỷ</button>
          <button type="submit" form="role-form" className="adm-btn primary" disabled={busy}>{busy ? "Đang lưu…" : role ? "Lưu thay đổi" : "Tạo vai trò"}</button>
        </>
      }
    >
      <form id="role-form" onSubmit={save} style={{ display: "grid", gap: 14 }} noValidate>
        {msg ? <div className="adm-alert">{msg}</div> : null}
        {role?.users ? <div className="adm-alert warn">{role.users} nhân viên đang giữ vai trò này — thay đổi có hiệu lực ngay khi lưu.</div> : null}
        <div className="adm-form">
          <Field label="Tên vai trò" error={errors.name} htmlFor="role-name">
            <input id="role-name" className="adm-input" value={name} maxLength={60} autoFocus onChange={(e) => setName(e.target.value)} placeholder="vd Kế toán, Chăm sóc khách hàng" aria-invalid={!!errors.name} />
          </Field>
          <Field label="Mô tả" error={errors.description} htmlFor="role-desc">
            <input id="role-desc" className="adm-input" value={desc} maxLength={300} onChange={(e) => setDesc(e.target.value)} />
          </Field>
        </div>
        <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
          <input className="adm-input" style={{ flex: "1 1 180px" }} value={q} onChange={(e) => setQ(e.target.value)} placeholder="Tìm quyền…" aria-label="Tìm quyền" />
          <button type="button" className="adm-btn sm" onClick={() => setOn(new Set(all.map((p) => p.key)))}>Chọn tất cả</button>
          <button type="button" className="adm-btn sm ghost" onClick={() => setOn(new Set())}>Bỏ chọn hết</button>
        </div>
        {shown.map((g) => {
          const keys = g.list.map((p) => p.key);
          const n = keys.filter((k) => on.has(k)).length;
          return (
            <fieldset key={g.key} className="adm-perm">
              <legend>
                <label>
                  <input type="checkbox" checked={n === keys.length} ref={(el) => { if (el) el.indeterminate = n > 0 && n < keys.length; }} onChange={(e) => set(keys, e.target.checked)} aria-label={`Chọn tất cả quyền ${g.label}`} />
                  {g.label} <small>{n}/{keys.length}</small>
                </label>
              </legend>
              <div className="adm-perm-list">
                {g.list.map((p) => (
                  <label key={p.key}>
                    <input type="checkbox" checked={on.has(p.key)} onChange={(e) => set([p.key], e.target.checked)} />
                    <span>{p.label}{p.hint ? <small>{p.hint}</small> : null}</span>
                  </label>
                ))}
              </div>
            </fieldset>
          );
        })}
        {!shown.length ? <p className="muted">Không có quyền nào khớp.</p> : null}
      </form>
    </Dialog>
  );
}
