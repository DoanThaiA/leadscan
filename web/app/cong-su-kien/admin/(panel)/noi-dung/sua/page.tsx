"use client";

import { useRouter, useSearchParams } from "next/navigation";
import { Suspense, useCallback, useEffect, useState } from "react";

import { useAdmin } from "@/components/admin/AdminContext";
import { Editable } from "@/components/admin/Can";
import { CoverImageField } from "@/components/admin/CoverImageField";
import { Field, Icon, Skeleton } from "@/components/admin/ui";
import { LinkFields, PathList, PATHS_ID, Repeater, saveError, Text, useUnsaved } from "@/components/epc/admin/fields";
import { api, errMsg } from "@/lib/admin/api";
import { type EpcItem, type EpcPage, type EpcSection, SECTION_KINDS, TOKENS } from "@/lib/epc";

interface Resp { content: EpcPage; builtin: boolean; edited: boolean; revisions: { id: number; actor: string | null; created_at: string }[] }

const ITEM: EpcItem = { title: "", text: "", label: "", href: "" };
const SECTION: EpcSection = { kind: "text", title: "", text: "", image: "", items: [], button: "", href: "" };
const TEXT_HINT = "## tiêu đề nhỏ, - gạch đầu dòng, 1. đánh số, **chữ đậm**, [chữ](/duong-dan). Dòng trống = sang đoạn.";

// Ý nghĩa từng ô của mục con, theo loại khối
const ITEM_LABELS: Partial<Record<EpcSection["kind"], { title: string; text: string; label?: string; href?: boolean; add: string }>> = {
  cards: { title: "Tiêu đề thẻ", text: "Nội dung", label: "Nhãn nhỏ (có thể trống)", href: true, add: "Thêm thẻ" },
  stats: { title: "Con số", text: "Chú thích", add: "Thêm con số" },
  steps: { title: "Tên bước", text: "Mô tả", add: "Thêm bước" },
  faq: { title: "Câu hỏi", text: "Trả lời", add: "Thêm câu hỏi" },
  fees: { title: "Hạng hội viên", text: "Quyền lợi", label: "Mức phí", href: true, add: "Thêm hạng" },
};

function SectionFields({ s, set }: { s: EpcSection; set: (p: Partial<EpcSection>) => void }) {
  const it = ITEM_LABELS[s.kind];
  const list = s.kind === "event_list";
  return (
    <div className="adm-form">
      <Field label="Loại khối" full>
        <select className="adm-input" aria-label="Loại khối" value={s.kind} onChange={(e) => set({ kind: e.target.value as EpcSection["kind"] })}>
          {Object.entries(SECTION_KINDS).map(([k, v]) => <option key={k} value={k}>{v.name}</option>)}
        </select>
      </Field>
      {list ? null : <Text full label="Tiêu đề mục" value={s.title} max={300} onChange={(title) => set({ title })} />}
      <Text full label={list ? "Câu hiện khi chưa có sự kiện" : "Nội dung"} rows={s.kind === "text" ? 9 : 2} value={s.text} max={30000} hint={s.kind === "text" ? TEXT_HINT : undefined} onChange={(text) => set({ text })} />
      {it ? (
        <div className="full">
          <Repeater items={s.items} max={60} add={it.add} make={() => ({ ...ITEM })} name={(x, i) => x.title || `${it.title} ${i + 1}`} onChange={(items) => set({ items })}>
            {(x, upd) => (
              <div className="adm-form">
                <Text full={!it.label} label={it.title} value={x.title} max={300} onChange={(title) => upd({ title })} />
                {it.label ? <Text label={it.label} value={x.label} max={60} onChange={(label) => upd({ label })} /> : null}
                <Text full label={it.text} rows={3} value={x.text} max={4000} onChange={(text) => upd({ text })} />
                {it.href ? <Text full label="Link tới (có thể trống)" list={PATHS_ID} value={x.href} max={300} onChange={(href) => upd({ href })} /> : null}
              </div>
            )}
          </Repeater>
        </div>
      ) : null}
      {list ? null : (
        <>
          <Text label="Chữ trên nút (có thể trống)" value={s.button} max={80} onChange={(button) => set({ button })} />
          <Text label="Nút mở trang" list={PATHS_ID} value={s.href} max={300} onChange={(href) => set({ href })} />
        </>
      )}
      {list || s.kind === "cta" ? null : (
        <details className="full ec-more" open={Boolean(s.image)}>
          <summary>Ảnh của mục</summary>
          <CoverImageField label="Ảnh" endpoint="/epc/pages/images" hint="Ảnh ngang, rộng từ 1200px." placeholder="Hoặc dán đường dẫn https://…" value={s.image} onChange={(image) => set({ image })} />
        </details>
      )}
    </div>
  );
}

function Editor() {
  const path = useSearchParams().get("path") ?? "/";
  const { can } = useAdmin();
  const router = useRouter();
  const [d, setD] = useState<Resp | null>(null);
  const [v, setV] = useState<EpcPage | null>(null);
  const [pages, setPages] = useState<{ path: string; title: string }[]>([]);
  const [msg, setMsg] = useState<{ ok: boolean; text: string } | null>(null);
  const [busy, setBusy] = useState(false);
  const dirty = Boolean(d && v && JSON.stringify(v) !== JSON.stringify(d.content));
  useUnsaved(dirty);

  const apply = useCallback((r: Resp) => { setD(r); setV(r.content); }, []);
  const load = useCallback(() => api.get<Resp>(`/epc/pages/one?path=${encodeURIComponent(path)}`).then(apply, (e) => setMsg({ ok: false, text: errMsg(e) })), [path, apply]);

  useEffect(() => {
    document.title = "Sửa trang · Quản trị";
    void load();
    api.get<{ items: { path: string; title: string }[] }>("/epc/pages").then((r) => setPages(r.items), () => {});
  }, [load]);

  async function save() {
    if (!v) return;
    setBusy(true);
    setMsg(null);
    try {
      apply(await api.put<Resp>("/epc/pages", { content: v }));
      setMsg({ ok: true, text: "Đã lưu. Website đã cập nhật." });
    } catch (e) {
      setMsg({ ok: false, text: saveError(e) });
    } finally {
      setBusy(false);
    }
  }

  async function remove() {
    if (!d || !confirm(d.builtin ? "Bỏ mọi chỉnh sửa và đưa trang về nội dung mặc định?" : "Xoá trang này khỏi website?")) return;
    try {
      await api.del(`/epc/pages?path=${encodeURIComponent(path)}`);
      if (d.builtin) { await load(); setMsg({ ok: true, text: "Trang đã về nội dung mặc định." }); }
      else router.push("/admin/noi-dung");
    } catch (e) {
      setMsg({ ok: false, text: errMsg(e) });
    }
  }

  async function restore(id: number) {
    try {
      setV(await api.get<EpcPage>(`/epc/pages/revisions/${id}`));
      setMsg({ ok: true, text: "Đã nạp bản cũ vào khung sửa. Bấm Lưu để áp dụng lên website." });
      window.scrollTo({ top: 0, behavior: "smooth" });
    } catch (e) {
      setMsg({ ok: false, text: errMsg(e) });
    }
  }

  const alert = msg ? <div className={msg.ok ? "adm-alert ok" : "adm-alert"} role="alert" style={{ whiteSpace: "pre-line", marginBottom: 16 }}>{msg.text}</div> : null;
  if (!v || !d) return alert ?? <Skeleton h={400} />;
  const set = (p: Partial<EpcPage>) => setV({ ...v, ...p });

  return (
    <>
      <PathList pages={pages} />
      <div className="adm-head ec-bar">
        <div>
          <a href="/admin/noi-dung" className="ec-hint">← Các trang</a>
          <h1>{path === "/" ? "Trang chủ" : d.content.title}</h1>
          <p>{path}{dirty ? " · Có thay đổi chưa lưu" : ""}</p>
        </div>
        <div className="adm-actions">
          {d.content.visible ? <a className="adm-btn" href={path} target="_blank" rel="noopener"><Icon name="external" size={14} /> Xem trang</a> : null}
          {can("epc_site.edit") ? <button className="adm-btn primary" disabled={busy || !dirty} onClick={save}>{busy ? "Đang lưu…" : "Lưu"}</button> : null}
        </div>
      </div>
      {alert}
      <Editable perm="epc_site.edit">
        <div className="adm-grid side">
          <div className="adm-grid">
            <div className="adm-card">
              <div className="hd"><h2>Đầu trang</h2></div>
              <div className="bd adm-form">
                <Text full label="Tiêu đề" value={v.title} max={200} onChange={(title) => set({ title })} />
                <Text full label="Mô tả dưới tiêu đề" rows={2} value={v.lead} max={1000} onChange={(lead) => set({ lead })} />
                <div className="full">
                  <Repeater items={v.buttons} max={3} add="Thêm nút" make={() => ({ label: "", href: "" })} name={(b, i) => b.label || `Nút ${i + 1}`} onChange={(buttons) => set({ buttons })}>
                    {(b, upd) => <LinkFields value={b} onChange={upd} />}
                  </Repeater>
                </div>
              </div>
            </div>
            <div className="adm-card">
              <div className="hd"><h2>Các mục trong trang</h2></div>
              <div className="bd">
                <Repeater items={v.sections} max={40} add="Thêm mục" make={() => ({ ...SECTION })} name={(s, i) => `${i + 1}. ${s.title || SECTION_KINDS[s.kind].name}`} onChange={(sections) => set({ sections })}>
                  {(s, upd) => <SectionFields s={s} set={upd} />}
                </Repeater>
              </div>
            </div>
          </div>

          <div className="adm-grid">
            <div className="adm-card">
              <div className="hd"><h2>Hiển thị</h2></div>
              <div className="bd" style={{ display: "grid", gap: 12 }}>
                <label style={{ display: "flex", gap: 8 }}>
                  <input type="checkbox" checked={v.visible} disabled={path === "/"} onChange={(e) => set({ visible: e.target.checked })} /> Hiện trang trên website
                </label>
                <p className="ec-hint">Trang ẩn báo “không tìm thấy” và không có trong sitemap; menu và nút dẫn tới trang đó cũng tự ẩn.</p>
                <Text label="Tiêu đề trên Google (trống = dùng tiêu đề trang)" value={v.seo_title} max={200} onChange={(seo_title) => set({ seo_title })} />
                <Text label="Mô tả trên Google" rows={3} value={v.seo_description} max={400} onChange={(seo_description) => set({ seo_description })} />
              </div>
            </div>
            <div className="adm-card">
              <div className="hd"><h2>Chèn biểu phí vào chữ</h2></div>
              <div className="bd">
                <p className="ec-hint">Gõ ký hiệu dưới đây, website tự thay bằng số ở Cài đặt chung.</p>
                <dl className="ec-tokens">{Object.entries(TOKENS).map(([k, t]) => <div key={k}><dt><code>{`{${k}}`}</code></dt><dd>{t.name}</dd></div>)}</dl>
              </div>
            </div>
            <div className="adm-card">
              <div className="hd"><h2>Các bản trước</h2></div>
              <div className="bd ec-list">
                {d.revisions.length ? d.revisions.map((r) => (
                  <div key={r.id} className="ec-rev">
                    <span>{new Date(r.created_at).toLocaleString("vi-VN")}<small>{r.actor}</small></span>
                    <button type="button" className="adm-btn sm" onClick={() => restore(r.id)}>Nạp lại</button>
                  </div>
                )) : <p className="ec-hint">Chưa có. Mỗi lần lưu, bản cũ được giữ ở đây.</p>}
                {d.edited ? <button type="button" className="adm-btn sm danger" onClick={remove}>{d.builtin ? "Về nội dung mặc định" : "Xoá trang"}</button> : null}
              </div>
            </div>
          </div>
        </div>
      </Editable>
    </>
  );
}

export default function EpcPageEdit() {
  return <Suspense fallback={<Skeleton h={400} />}><Editor /></Suspense>;
}
