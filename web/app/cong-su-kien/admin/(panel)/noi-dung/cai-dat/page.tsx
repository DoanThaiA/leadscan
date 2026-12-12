"use client";

import { useEffect, useState } from "react";

import { useAdmin } from "@/components/admin/AdminContext";
import { Editable } from "@/components/admin/Can";
import { Field, Skeleton } from "@/components/admin/ui";
import { CmsTabs, LinkFields, PathList, Repeater, saveError, Text, useUnsaved } from "@/components/epc/admin/fields";
import { api, errMsg } from "@/lib/admin/api";
import { type EpcGuestEvent, type EpcMenuItem, type EpcSettings, guestEventLabel } from "@/lib/epc";

const NUMBERS: [keyof EpcSettings, string][] = [
  ["fee_factory", "Phí Hội viên Nhà máy (VNĐ/năm)"],
  ["fee_partner", "Phí Hội viên Đối tác giải pháp (VNĐ/năm)"],
  ["fee_international", "Phí Hội viên Quốc tế (VNĐ/năm)"],
  ["fee_join", "Phí gia nhập một lần (VNĐ)"],
  ["founding_seats", "Số suất sáng lập"],
  ["founding_discount", "Giảm cho hội viên sáng lập (%)"],
  ["founding_years", "Số năm giữ giá"],
];

function Menu({ items, max, onChange }: { items: EpcMenuItem[]; max: number; onChange: (v: EpcMenuItem[]) => void }) {
  return (
    <Repeater items={items} max={max} add="Thêm mục" make={() => ({ label: "", href: "", children: [] })} name={(m, i) => m.label || `Mục ${i + 1}`} onChange={onChange}>
      {(m, upd) => (
        <>
          <LinkFields value={m} onChange={upd} />
          <details className="ec-more">
            <summary>Mục con ({m.children.length})</summary>
            <Repeater items={m.children} max={12} add="Thêm mục con" make={() => ({ label: "", href: "" })} name={(c, i) => c.label || `Mục con ${i + 1}`} onChange={(children) => upd({ children })}>
              {(c, updC) => <LinkFields value={c} onChange={updC} />}
            </Repeater>
          </details>
        </>
      )}
    </Repeater>
  );
}

export default function EpcSettingsAdmin() {
  const { can, user } = useAdmin();
  const [saved, setSaved] = useState("");
  const [v, setV] = useState<EpcSettings | null>(null);
  const [pages, setPages] = useState<{ path: string; title: string }[]>([]);
  const [events, setEvents] = useState<EpcGuestEvent[] | null>(null);
  const [msg, setMsg] = useState<{ ok: boolean; text: string } | null>(null);
  const [busy, setBusy] = useState(false);
  const dirty = Boolean(v) && JSON.stringify(v) !== saved;
  useUnsaved(dirty);

  const apply = (r: EpcSettings) => { setV(r); setSaved(JSON.stringify(r)); };
  useEffect(() => {
    document.title = "Cài đặt website · Quản trị";
    api.get<EpcSettings>("/epc/content").then(apply, (e) => setMsg({ ok: false, text: errMsg(e) }));
    api.get<{ items: { path: string; title: string }[] }>("/epc/pages").then((r) => setPages(r.items), () => {});
    api.get<{ items: EpcGuestEvent[] }>("/epc/guest-events").then((r) => setEvents(r.items), () => {});
  }, []);

  async function save() {
    setBusy(true);
    setMsg(null);
    try {
      apply(await api.put<EpcSettings>("/epc/content", v));
      setMsg({ ok: true, text: "Đã lưu. Website đã cập nhật." });
    } catch (e) {
      setMsg({ ok: false, text: saveError(e) });
    } finally {
      setBusy(false);
    }
  }

  const alert = msg ? <div className={msg.ok ? "adm-alert ok" : "adm-alert"} role="alert" style={{ whiteSpace: "pre-line", marginBottom: 16 }}>{msg.text}</div> : null;
  if (!v) return alert ?? <Skeleton h={400} />;
  const set = (p: Partial<EpcSettings>) => setV({ ...v, ...p });

  return (
    <>
      <PathList pages={pages} />
      <div className="adm-head ec-bar">
        <div><h1>Cài đặt chung</h1><p>Dùng cho mọi trang của website{dirty ? " · Có thay đổi chưa lưu" : ""}</p></div>
        {can("epc_site.edit") ? <button className="adm-btn primary" disabled={busy || !dirty} onClick={save}>{busy ? "Đang lưu…" : "Lưu"}</button> : null}
      </div>
      <CmsTabs on="cai-dat" />
      {alert}
      <Editable perm="epc_site.edit">
        <div className="adm-grid">
          <div className="adm-card">
            <div className="hd"><h2>Biểu phí</h2></div>
            <div className="bd adm-form">
              {NUMBERS.map(([k, label]) => (
                <Field key={k} label={label} htmlFor={`n-${k}`}>
                  <input id={`n-${k}`} className="adm-input" inputMode="numeric" value={(v[k] as number).toLocaleString("vi-VN")} onChange={(e) => set({ [k]: Number(e.target.value.replace(/\D/g, "")) })} />
                </Field>
              ))}
              <Text full label="Ghi chú dưới bảng phí" value={v.fee_note} max={300} hint="Xoá trống khi biểu phí đã được phê duyệt." onChange={(fee_note) => set({ fee_note })} />
              <label className="full fld">Ngày nghỉ khi tính hạn phản hồi
                <textarea className="adm-input" rows={3} placeholder="2027-01-01" defaultValue={(v.closed_days ?? []).join("\n")}
                  onBlur={(e) => set({ closed_days: e.target.value.split(/[,\s]+/).filter(Boolean) })} />
              </label>
              {user.role === "admin" ? <>
                <Text label="Mã BIN ngân hàng thu hội phí" value={v.fee_bank_bin ?? ""} max={6} onChange={(fee_bank_bin) => set({ fee_bank_bin })} />
                <Text label="Số tài khoản EPC" value={v.fee_bank_account ?? ""} max={30} onChange={(fee_bank_account) => set({ fee_bank_account })} />
                <Text full label="Tên chủ tài khoản EPC" value={v.fee_bank_name ?? ""} max={120} onChange={(fee_bank_name) => set({ fee_bank_name })} />
              </> : null}
            </div>
          </div>
          <div className="adm-card">
            <div className="hd"><h2>Liên hệ và nhận đơn</h2></div>
            <div className="bd adm-form">
              <Text label="Điện thoại" value={v.phone} max={30} onChange={(phone) => set({ phone })} />
              <Text label="Email công khai" value={v.email} max={150} onChange={(email) => set({ email })} />
              <Text full label="Địa chỉ" value={v.address} max={300} onChange={(address) => set({ address })} />
              <Text full label="Email nhận thông báo đơn mới" value={v.notify_email ?? ""} max={150} hint="Không hiện trên website. Trống thì gửi về hộp thư chung của LeadScan." onChange={(notify_email) => set({ notify_email })} />
              <Text full label="Câu đồng ý ở cuối form" value={v.consent_text} max={500} onChange={(consent_text) => set({ consent_text })} />
            </div>
          </div>
          <div className="adm-card">
            <div className="hd"><h2>Dữ liệu demo</h2></div>
            <div className="bd">
              <label><input type="checkbox" checked={Boolean(v.show_demo)} onChange={(e) => set({ show_demo: e.target.checked })} />
                {" "}Hiện Chi hội, ghế và danh bạ mẫu khi chưa công bố Chi hội chính thức
              </label>
            </div>
          </div>
          <div className="adm-card">
            <div className="hd"><h2>Phiên cho khách dự thử</h2></div>
            <div className="bd" style={{ display: "grid", gap: 12 }}>
              <p className="ec-hint">Chọn các sự kiện EPC đã công bố và còn mở để khách chọn phiên. Khi chưa có phiên, ban thư ký tiếp nhận đăng ký và xếp lịch thủ công.</p>
              {events === null ? <p>Chưa tải được các phiên.</p> : events.length ? events.map((event) => {
                const ids = v.guest_event_ids ?? [];
                const checked = ids.includes(event.id);
                return (
                  <label key={event.id}><input type="checkbox" checked={checked} onChange={() => {
                    const active = ids.filter((id) => events.some((e) => e.id === id));
                    set({ guest_event_ids: checked ? active.filter((id) => id !== event.id) : [...active, event.id] });
                  }} /> {guestEventLabel(event)}</label>
                );
              }) : <p>Chưa có sự kiện EPC phù hợp để mở đăng ký dự thử.</p>}
            </div>
          </div>
          <div className="adm-card">
            <div className="hd"><h2>Menu trên đầu trang</h2></div>
            <div className="bd"><Menu items={v.menu} max={10} onChange={(menu) => set({ menu })} /></div>
          </div>
          <div className="adm-card">
            <div className="hd"><h2>Nút nổi bật trên đầu trang</h2></div>
            <div className="bd"><LinkFields value={v.cta} onChange={(p) => set({ cta: { ...v.cta, ...p } })} /></div>
          </div>
          <div className="adm-card">
            <div className="hd"><h2>Chân trang</h2></div>
            <div className="bd" style={{ display: "grid", gap: 16 }}>
              <Text label="Giới thiệu ngắn" rows={3} value={v.footer_text} max={1000} onChange={(footer_text) => set({ footer_text })} />
              <Menu items={v.footer} max={6} onChange={(footer) => set({ footer })} />
            </div>
          </div>
        </div>
      </Editable>
    </>
  );
}
