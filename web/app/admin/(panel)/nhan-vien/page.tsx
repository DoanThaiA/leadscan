"use client";

import Link from "next/link";
import { type FormEvent, useCallback, useEffect, useState } from "react";

import { useAdmin } from "@/components/admin/AdminContext";
import { Dialog, Field, Icon, initials, Skeleton } from "@/components/admin/ui";
import { api, ApiError } from "@/lib/admin/api";
import { fmtDateTime, fromNow } from "@/lib/admin/format";
import type { Role, RoleRow, RolesResp, User } from "@/lib/admin/types";

type Errors = Record<string, string>;

/** Cổng sự kiện gán được cho tài khoản (backend/app/sites.py) */
const PORTAL_LABEL: Record<string, string> = { c89: "Cổng CEO 1989", epc: "Cổng EPC" };

/** Giá trị ô chọn vai trò: "admin" hoặc id vai trò */
const roleValue = (u: User) => (u.role === "admin" ? "admin" : u.role_id ? String(u.role_id) : "");
const rolePick = (v: string): { role: Role; role_id?: number } => (v === "admin" ? { role: "admin" } : { role: "staff", role_id: Number(v) });

function RoleOptions({ roles }: { roles: RoleRow[] | null }) {
  return (
    <>
      {(roles ?? []).map((r) => <option key={r.id} value={r.id}>{r.name}</option>)}
      <option value="admin">Quản trị viên (toàn quyền)</option>
    </>
  );
}

export default function StaffPage() {
  const { user: me, meta, reloadMeta } = useAdmin();
  const [users, setUsers] = useState<User[] | null>(null);
  const [roles, setRoles] = useState<RoleRow[] | null>(null);
  const [error, setError] = useState("");
  const [creating, setCreating] = useState(false);
  const [resetFor, setResetFor] = useState<User | null>(null);

  const load = useCallback(() => {
    api.get<User[]>("/users").then(setUsers, (e) => setError(e.message));
    api.get<RolesResp>("/roles").then((r) => setRoles(r.items), (e) => setError(e.message));
  }, []);

  useEffect(() => {
    document.title = "Nhân viên · Quản trị LeadScan";
    load();
  }, [load]);

  async function update(u: User, body: Partial<{ role: Role; role_id: number; is_active: boolean; enrich_role: string; site: string }>) {
    try {
      await api.patch(`/users/${u.id}`, body);
      load();
      reloadMeta();
    } catch (e) {
      alert(e instanceof ApiError ? e.message : "Không cập nhật được.");
    }
  }

  function changeRole(u: User, v: string) {
    if (!v) return;
    if (v === "admin" && !confirm(`Cấp TOÀN QUYỀN quản trị cho ${u.full_name}? Người này quản lý được cả nhân viên và vai trò.`)) return;
    update(u, rolePick(v));
  }

  return (
    <>
      <div className="adm-head">
        <div>
          <h1>Nhân viên</h1>
          <p>Tài khoản đăng nhập trang quản trị. Nhân viên có đúng các quyền của vai trò được gán; tạo vai trò và chọn từng quyền ở <Link href="/admin/vai-tro" style={{ color: "var(--brand-600)" }}>Vai trò & quyền</Link>. Quản trị viên có mọi quyền.</p>
          <p style={{ marginTop: 6 }}>Cột <b>Phạm vi</b>: chọn một cổng sự kiện (CEO 1989, EPC) thì tài khoản chỉ đăng nhập được ở <span className="mono">c89.leadscan.net/admin</span> / <span className="mono">epc.leadscan.net/admin</span> và chỉ quản lý sự kiện, đăng ký của cổng đó — không vào được dữ liệu khác của LeadScan.</p>
        </div>
        <button className="adm-btn primary" onClick={() => setCreating(true)}><Icon name="plus" size={16} /> Thêm nhân viên</button>
      </div>

      {error ? <div className="adm-alert" style={{ marginBottom: 16 }}>{error}</div> : null}

      <section className="adm-card">
        {!users ? (
          <div className="bd" style={{ display: "grid", gap: 12 }}>{[1, 2, 3].map((i) => <Skeleton key={i} h={22} />)}</div>
        ) : (
          <div className="adm-table-wrap">
            <table className="adm-table">
              <thead>
                <tr><th>Nhân viên</th><th>Phạm vi</th><th>Vai trò</th><th>Làm giàu theo MST</th><th>Trạng thái</th><th>Đăng nhập gần nhất</th><th style={{ textAlign: "right" }}>Thao tác</th></tr>
              </thead>
              <tbody>
                {users.map((u) => {
                  const self = u.id === me.id;
                  return (
                    <tr key={u.id}>
                      <td>
                        <div style={{ display: "flex", gap: 10, alignItems: "center" }}>
                          <span className="adm-avatar">{initials(u.full_name)}</span>
                          <div>
                            <div className="name">{u.full_name}{self ? <span className="muted" style={{ fontWeight: 400 }}> (bạn)</span> : null}</div>
                            <div className="sub">{u.email}</div>
                          </div>
                        </div>
                      </td>
                      <td>
                        <select className="adm-input" style={{ width: 170, height: 32 }} value={u.site ?? ""} disabled={self} onChange={(e) => { const v = e.target.value; const label = v ? PORTAL_LABEL[v] : "LeadScan"; if (confirm(`Chuyển ${u.full_name} sang phạm vi “${label}”? Tài khoản sẽ bị đăng xuất và phải đăng nhập lại.`)) update(u, { site: v }); }} aria-label={`Phạm vi của ${u.full_name}`}>
                          <option value="">LeadScan (toàn hệ thống)</option>
                          {Object.entries(PORTAL_LABEL).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
                        </select>
                      </td>
                      <td>
                        <select className="adm-input" style={{ width: 190, height: 32 }} value={roleValue(u)} disabled={self || !roles} onChange={(e) => changeRole(u, e.target.value)} aria-label={`Vai trò của ${u.full_name}`}>
                          {roleValue(u) === "" ? <option value="">Chưa gán vai trò</option> : null}
                          <RoleOptions roles={roles} />
                        </select>
                      </td>
                      <td>
                        {u.role === "admin" && !u.site ? (
                          <select className="adm-input" style={{ width: 190, height: 32 }} value={u.enrich_role ?? ""} onChange={(e) => update(u, { enrich_role: e.target.value })} aria-label={`Mức làm giàu dữ liệu của ${u.full_name}`}>
                            <option value="">{`Mặc định (${meta.enrich_roles.quan_tri})`}</option>
                            {Object.entries(meta.enrich_roles).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
                          </select>
                        ) : <span className="muted">{u.enrich_access ? "Theo vai trò" : "Không truy cập"}</span>}
                      </td>
                      <td>
                        {u.is_active ? <span className="adm-badge s-active">Đang hoạt động</span> : <span className="adm-badge s-suspended">Đã khoá</span>}
                      </td>
                      <td title={fmtDateTime(u.last_login_at)}>{u.last_login_at ? fromNow(u.last_login_at) : <span className="muted">Chưa đăng nhập</span>}</td>
                      <td>
                        <div className="adm-actions">
                          <button className="adm-btn sm" onClick={() => setResetFor(u)}>Đặt lại mật khẩu</button>
                          {!self ? (
                            <button className={u.is_active ? "adm-btn sm danger" : "adm-btn sm"} onClick={() => update(u, { is_active: !u.is_active })}>
                              {u.is_active ? "Khoá" : "Mở khoá"}
                            </button>
                          ) : null}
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

      <CreateUserDialog open={creating} onClose={() => setCreating(false)} onCreated={() => { setCreating(false); load(); reloadMeta(); }} roles={roles} />
      <ResetPasswordDialog user={resetFor} onClose={() => setResetFor(null)} />
    </>
  );
}

function CreateUserDialog({ open, onClose, onCreated, roles }: { open: boolean; onClose: () => void; onCreated: () => void; roles: RoleRow[] | null }) {
  const [errors, setErrors] = useState<Errors>({});
  const [msg, setMsg] = useState("");
  const [busy, setBusy] = useState(false);

  async function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const f = Object.fromEntries(new FormData(e.currentTarget)) as Record<string, string>;
    setBusy(true);
    setErrors({});
    setMsg("");
    try {
      const { role_pick, ...rest } = f;
      if (!role_pick) {
        setErrors({ role_id: "Vui lòng chọn vai trò." });
        return;
      }
      await api.post("/users", { ...rest, ...rolePick(role_pick) });
      (e.target as HTMLFormElement).reset();
      onCreated();
    } catch (err) {
      if (err instanceof ApiError) {
        setMsg(err.message);
        setErrors(err.fields);
      }
    } finally {
      setBusy(false);
    }
  }

  return (
    <Dialog open={open} title="Thêm nhân viên" onClose={onClose}>
      {open ? (
        <form className="adm-form" onSubmit={submit} noValidate>
          {msg ? <div className="adm-alert full">{msg}</div> : null}
          <Field label="Họ và tên" error={errors.full_name} full htmlFor="u-name">
            <input id="u-name" className="adm-input" name="full_name" maxLength={100} autoFocus aria-invalid={!!errors.full_name} />
          </Field>
          <Field label="Email đăng nhập" error={errors.email} full htmlFor="u-email">
            <input id="u-email" className="adm-input" name="email" type="email" maxLength={150} autoComplete="off" aria-invalid={!!errors.email} />
          </Field>
          <Field label="Phạm vi" error={errors.site} full htmlFor="u-site">
            <select id="u-site" className="adm-input" name="site" defaultValue="">
              <option value="">Nhân viên LeadScan (toàn hệ thống theo vai trò)</option>
              {Object.entries(PORTAL_LABEL).map(([k, v]) => <option key={k} value={k}>{v} — chỉ quản lý sự kiện của cổng</option>)}
            </select>
          </Field>
          <Field label="Vai trò" error={errors.role_id ?? errors.role} full htmlFor="u-role">
            <select id="u-role" className="adm-input" name="role_pick" defaultValue="">
              <option value="">Chọn vai trò…</option>
              <RoleOptions roles={roles} />
            </select>
          </Field>
          <Field label="Mật khẩu ban đầu (≥ 10 ký tự)" error={errors.password} full htmlFor="u-pw">
            <input id="u-pw" className="adm-input" name="password" type="password" minLength={10} autoComplete="new-password" aria-invalid={!!errors.password} />
          </Field>
          <p className="muted full" style={{ fontSize: 12.5 }}>Gửi mật khẩu cho nhân viên qua kênh riêng và nhắc họ đổi ở mục “Tài khoản của tôi”.</p>
          <div className="adm-actions full">
            <button type="button" className="adm-btn" onClick={onClose}>Huỷ</button>
            <button type="submit" className="adm-btn primary" disabled={busy}>{busy ? "Đang tạo…" : "Tạo tài khoản"}</button>
          </div>
        </form>
      ) : null}
    </Dialog>
  );
}

function ResetPasswordDialog({ user, onClose }: { user: User | null; onClose: () => void }) {
  const [msg, setMsg] = useState("");
  const [done, setDone] = useState(false);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    setMsg("");
    setDone(false);
  }, [user]);

  async function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    if (!user) return;
    const pw = String(new FormData(e.currentTarget).get("password") ?? "");
    setBusy(true);
    setMsg("");
    try {
      await api.patch(`/users/${user.id}`, { password: pw });
      setDone(true);
    } catch (err) {
      setMsg(err instanceof ApiError ? err.fields.password ?? err.message : "Không đặt lại được.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <Dialog open={user !== null} title={`Đặt lại mật khẩu — ${user?.full_name ?? ""}`} onClose={onClose}>
      {user ? (
        done ? (
          <>
            <div className="adm-alert ok">Đã đặt mật khẩu mới. {user.full_name} đã bị đăng xuất khỏi mọi thiết bị.</div>
            <div className="adm-actions"><button className="adm-btn primary" onClick={onClose}>Xong</button></div>
          </>
        ) : (
          <form onSubmit={submit} style={{ display: "grid", gap: 14 }}>
            {msg ? <div className="adm-alert">{msg}</div> : null}
            <Field label="Mật khẩu mới (≥ 10 ký tự)" htmlFor="r-pw">
              <input id="r-pw" className="adm-input" name="password" type="password" minLength={10} autoComplete="new-password" autoFocus />
            </Field>
            <div className="adm-actions">
              <button type="button" className="adm-btn" onClick={onClose}>Huỷ</button>
              <button type="submit" className="adm-btn primary" disabled={busy}>{busy ? "Đang lưu…" : "Đặt mật khẩu"}</button>
            </div>
          </form>
        )
      ) : null}
    </Dialog>
  );
}
