"use client";

import { type FormEvent, useEffect, useState } from "react";

import { useAdmin } from "@/components/admin/AdminContext";
import { Field, Icon } from "@/components/admin/ui";
import { useAdminBrand } from "@/components/sites/SiteContext";
import { api, ApiError, errMsg } from "@/lib/admin/api";
import { fmtDateTime } from "@/lib/admin/format";

type McpStatus = { active: boolean; endpoint: string; hint?: string; created_at?: string | null; last_used_at?: string | null; last_client?: string };

/** Kết nối AI quản trị (MCP, backend/app/routes/admin_mcp.py) — chỉ quản trị viên LeadScan. Tách khỏi kết nối AI của đối tác. */
function AdminMcpCard() {
  const [st, setSt] = useState<McpStatus | null>(null);
  const [fresh, setFresh] = useState("");
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState("");

  useEffect(() => {
    api.get<McpStatus>("/mcp").then(setSt, (e) => setErr(errMsg(e)));
  }, []);

  async function create() {
    if (st?.active && !confirm("Tạo URL mới sẽ ngắt URL đang dùng. Claude đã kết nối bằng URL cũ cần dán lại URL mới. Tiếp tục?")) return;
    setBusy(true);
    setErr("");
    try {
      const r = await api.post<McpStatus & { url: string }>("/mcp/token");
      setFresh(r.url);
      setSt({ ...r, endpoint: st?.endpoint ?? "" });
    } catch (e) {
      setErr(errMsg(e));
    } finally {
      setBusy(false);
    }
  }

  async function revoke() {
    if (!confirm("Thu hồi URL kết nối AI quản trị? Claude sẽ không đọc / sửa dữ liệu được nữa.")) return;
    setBusy(true);
    setErr("");
    try {
      await api.del("/mcp/token");
      setFresh("");
      setSt((s) => ({ active: false, endpoint: s?.endpoint ?? "" }));
    } catch (e) {
      setErr(errMsg(e));
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className="adm-card" style={{ maxWidth: 720, marginTop: 16 }}>
      <div className="hd"><h2>Kết nối AI quản trị (MCP)</h2></div>
      <div className="bd" style={{ display: "grid", gap: 12 }}>
        <p className="muted" style={{ fontSize: 13 }}>
          Hỏi đáp và sửa cơ hội, bài viết, sự kiện, đăng ký sự kiện ngay trong Claude. Claude dùng đúng quyền quản trị của bạn —
          tạo mới mặc định là nháp, xoá mặc định là ẩn, xoá vĩnh viễn phải xác nhận mã. Khác với URL kết nối của đối tác.
        </p>
        {err ? <div className="adm-alert" role="alert">{err}</div> : null}
        {!st ? (
          <p className="muted">Đang tải…</p>
        ) : fresh ? (
          <>
            <div className="adm-alert warn">
              Chép URL này ngay — chỉ hiện <b>1 lần</b>. Ai có URL đều sửa / ẩn được dữ liệu dưới tên bạn: giữ như mật khẩu, không gửi cho đối tác.
            </div>
            <div style={{ display: "flex", gap: 8, alignItems: "center", flexWrap: "wrap" }}>
              <code style={{ wordBreak: "break-all", flex: "1 1 260px" }}>{fresh}</code>
              <button type="button" className="adm-btn sm" onClick={() => navigator.clipboard?.writeText(fresh).catch(() => {})}>
                <Icon name="copy" size={14} /> Chép URL
              </button>
            </div>
            <p className="muted" style={{ fontSize: 13 }}>
              Claude (web / máy tính): Settings → Connectors → Add custom connector → Name “LeadScan Quản trị”, dán URL. Claude Code:{" "}
              <code>claude mcp add --transport http leadscan-admin {fresh}</code>
            </p>
          </>
        ) : st.active ? (
          <dl className="adm-kv">
            <dt>Trạng thái</dt><dd><span className="adm-badge s-active">Đang hoạt động</span></dd>
            <dt>URL</dt><dd className="mono">…/api/mcp-admin/lsa_…{st.hint}</dd>
            <dt>Tạo lúc</dt><dd>{fmtDateTime(st.created_at)}</dd>
            <dt>Dùng lần cuối</dt><dd>{st.last_used_at ? fmtDateTime(st.last_used_at) : "Chưa dùng"}</dd>
          </dl>
        ) : (
          <p>Chưa có URL kết nối.</p>
        )}
        {st ? (
          <div className="adm-actions" style={{ justifyContent: "flex-start" }}>
            <button type="button" className="adm-btn primary" onClick={create} disabled={busy}>
              <Icon name={st.active ? "refresh" : "plus"} size={14} /> {busy ? "Đang xử lý…" : st.active ? "Tạo URL mới" : "Tạo URL kết nối"}
            </button>
            {st.active ? <button type="button" className="adm-btn ghost" onClick={revoke} disabled={busy}>Thu hồi</button> : null}
          </div>
        ) : null}
      </div>
    </section>
  );
}

export default function AccountPage() {
  const { user, meta } = useAdmin();
  const brand = useAdminBrand();
  const [msg, setMsg] = useState<{ ok: boolean; text: string } | null>(null);
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    document.title = `Tài khoản · ${brand}`;
  }, [brand]);

  async function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const form = e.currentTarget;
    const f = Object.fromEntries(new FormData(form)) as Record<string, string>;
    setErrors({});
    setMsg(null);
    if (f.new_password !== f.confirm) {
      setErrors({ confirm: "Mật khẩu nhập lại không khớp." });
      return;
    }
    setBusy(true);
    try {
      await api.post("/auth/password", { current_password: f.current_password, new_password: f.new_password });
      form.reset();
      setMsg({ ok: true, text: "Đã đổi mật khẩu." });
    } catch (err) {
      if (err instanceof ApiError) {
        setMsg({ ok: false, text: err.message });
        setErrors(err.fields);
      }
    } finally {
      setBusy(false);
    }
  }

  return (
    <>
      <div className="adm-head">
        <div>
          <h1>Tài khoản của tôi</h1>
          <p>{user.full_name} · {user.email} · {user.role_name}</p>
        </div>
      </div>
      <section className="adm-card" style={{ maxWidth: 520 }}>
        <div className="hd"><h2>Đổi mật khẩu</h2></div>
        <form className="bd" onSubmit={submit} style={{ display: "grid", gap: 14 }} noValidate>
          {msg ? <div className={msg.ok ? "adm-alert ok" : "adm-alert"} role="status">{msg.text}</div> : null}
          <Field label="Mật khẩu hiện tại" error={errors.current_password} htmlFor="a-cur">
            <input id="a-cur" className="adm-input" type="password" name="current_password" autoComplete="current-password" />
          </Field>
          <Field label="Mật khẩu mới (≥ 10 ký tự)" error={errors.new_password} htmlFor="a-new">
            <input id="a-new" className="adm-input" type="password" name="new_password" autoComplete="new-password" minLength={10} />
          </Field>
          <Field label="Nhập lại mật khẩu mới" error={errors.confirm} htmlFor="a-cf">
            <input id="a-cf" className="adm-input" type="password" name="confirm" autoComplete="new-password" />
          </Field>
          <div className="adm-actions">
            <button className="adm-btn primary" disabled={busy}>{busy ? "Đang lưu…" : "Đổi mật khẩu"}</button>
          </div>
        </form>
      </section>
      {user.role === "admin" && !user.site ? <AdminMcpCard /> : null}
    </>
  );
}
